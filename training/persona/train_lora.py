"""Standalone Qwen3 LoRA training. Import heavy dependencies only at execution."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import re
import time

import yaml


ROOT = Path(__file__).resolve().parent
TARGETS = ['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj']
IGNORE = -100


def load_config(path):
    cfg = yaml.safe_load(path.read_text('utf-8'))
    positive = {'r', 'alpha', 'epochs', 'max_seq_len', 'batch_size', 'grad_accum', 'save_steps'}
    numeric = {'learning_rate', 'dropout', 'general_ratio'}
    required = positive | numeric | {'model_name', 'revision', 'bf16', 'seed', 'general_path'}
    if not isinstance(cfg, dict) or set(cfg) != required:
        raise ValueError('config.yaml의 설정 항목을 확인하세요.')
    if cfg['model_name'] != 'Qwen/Qwen3-1.7B' or not re.fullmatch('[0-9a-f]{40}', str(cfg['revision'])):
        raise ValueError('model_name 또는 revision을 확인하세요.')
    if type(cfg['bf16']) is not bool or type(cfg['seed']) is not int or not 0 <= cfg['seed'] < 2**32:
        raise ValueError('bf16 또는 seed를 확인하세요.')
    if any(type(cfg[key]) is not int or cfg[key] <= 0 for key in positive):
        raise ValueError('배치 크기, 길이, 학습 횟수 및 LoRA 차원은 양의 정수여야 합니다.')
    if any(type(cfg[k]) not in (int, float) or not math.isfinite(cfg[k]) for k in numeric):
        raise ValueError('learning_rate, dropout, general_ratio는 유한한 수여야 합니다.')
    if not 0 < cfg['learning_rate'] < 1 or not 0 <= cfg['dropout'] < 1:
        raise ValueError('learning_rate 또는 dropout의 범위를 확인하세요.')
    if cfg['general_ratio'] != 0 and not .2 <= cfg['general_ratio'] <= .3:
        raise ValueError('general_ratio는 0 또는 0.2~0.3만 허용합니다.')
    if not isinstance(cfg['general_path'], str) or not cfg['general_path'].strip():
        raise ValueError('general_path에 JSONL 경로를 지정하세요.')
    return cfg


def read_data(path, limit=None):
    conversations = []
    with path.open(encoding='utf-8') as source:
        for number, line in enumerate(source, 1):
            row = json.loads(line)
            entries = row.get('messages') if isinstance(row, dict) else None
            if not isinstance(entries, list) or len(entries) < 3 or len(entries) % 2 == 0:
                raise ValueError(f'{path}:{number} system 뒤에 질문과 답변 쌍이 필요합니다.')
            roles = ['system'] + ['user', 'assistant'] * (len(entries) // 2)
            for entry, role in zip(entries, roles):
                if (not isinstance(entry, dict) or set(entry) != {'role', 'content'}
                        or entry['role'] != role or not isinstance(entry['content'], str)
                        or not entry['content'].strip()
                        or re.search(r'<\||</?think>|</?tool_(call|response)>', entry['content'])):
                    raise ValueError(f'{path}:{number} {role} 메시지 형식 또는 제어 토큰을 확인하세요.')
            conversations.append(entries)
            if len(conversations) == limit:
                break
    if not conversations:
        raise ValueError(f'{path} 데이터가 비어 있습니다.')
    return conversations


def training_data(root, cfg, dry_run):
    train = read_data(root / 'data/train.jsonl', 10 if dry_run else None)
    if dry_run:
        if len(train) != 10:
            raise ValueError('CPU 점검에는 학습 대화 10개가 필요합니다.')
        return train, []
    val = read_data(root / 'data/val.jsonl')
    ratio = cfg['general_ratio']
    if ratio:
        count = round(len(train) * ratio / (1 - ratio))
        general = read_data(root / cfg['general_path'])
        heldout = read_data(root / 'data/heldout.jsonl')
        reserved = {c[-2]['content'] for c in val + heldout}
        pool = [c for c in general if c[-2]['content'] not in reserved]
        if len(pool) < count:
            raise ValueError(f'검증·평가 질문과 겹치지 않는 일반 대화 {count}개가 필요합니다.')
        train += random.Random(cfg['seed']).sample(pool, count)
    return train, val


def tokenize(messages, tokenizer, max_seq_len):
    """Only the final answer and its terminator are targets. History is context."""
    prompt = tokenizer.apply_chat_template(
        messages[:-1], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    if not prompt.endswith('<|im_start|>assistant\n<think>\n\n</think>\n\n'):
        raise ValueError('Qwen3 non-thinking 템플릿을 확인하세요.')
    prefix = tokenizer.encode(prompt, add_special_tokens=False)
    answer = tokenizer.encode(messages[-1]['content'], add_special_tokens=False)
    answer.append(tokenizer.convert_tokens_to_ids('<|im_end|>'))
    if len(prefix) + len(answer) > max_seq_len:
        raise ValueError(f'대화가 {len(prefix) + len(answer)}토큰입니다. max_seq_len을 늘리세요.')
    return dict(input_ids=prefix + answer, attention_mask=[1] * (len(prefix) + len(answer)),
                labels=[IGNORE] * len(prefix) + answer)


def write_json(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', 'utf-8')
    temp.replace(path)


def latest_checkpoint(folder):
    # The callback writes progress.json after Trainer has saved the optimizer and adapter.
    complete = [p for p in folder.glob('checkpoint-*')
                if re.fullmatch('checkpoint-[0-9]+', p.name) and (p / 'progress.json').is_file()]
    if not complete:
        raise ValueError('저장 완료된 체크포인트가 없습니다.')
    return max(complete, key=lambda p: int(p.name.split('-')[1]))


def run(root, dry_run=False, resume=False, tokenizer_dir=None):
    config_file = root / 'config.yaml'
    config_sha256 = hashlib.sha256(config_file.read_bytes()).hexdigest()
    cfg = load_config(config_file)
    train, val = training_data(root, cfg, dry_run)
    out = root / 'outputs'
    if dry_run:
        out /= 'dry-run'
    elif tokenizer_dir:
        raise ValueError('--tokenizer-dir는 --dry-run에서만 사용할 수 있습니다.')
    checkpoints = root / 'checkpoints'
    signature = hashlib.sha256(json.dumps([cfg, train, val], sort_keys=True).encode()).hexdigest()
    fingerprint = checkpoints / 'input.sha256'
    previous = None
    prior = dict(train_seconds=0, peak_gpu_bytes=0)
    if resume:
        if not fingerprint.exists() or fingerprint.read_text().strip() != signature:
            raise ValueError('체크포인트를 만든 데이터와 설정으로 재개하세요.')
        previous = latest_checkpoint(checkpoints)
        prior = json.loads((previous / 'progress.json').read_text())
    elif not dry_run and ((out / 'adapter').exists() or any(checkpoints.glob('checkpoint-*'))):
        raise ValueError('기존 학습이 있습니다. --resume 또는 별도 묶음 폴더를 사용하세요.')

    if not dry_run:
        from unsloth import FastLanguageModel
    import torch
    from transformers import (AutoTokenizer, DataCollatorForSeq2Seq, Trainer,
                              TrainerCallback, TrainingArguments, set_seed)

    if not dry_run:
        if not torch.cuda.is_available():
            raise RuntimeError('CUDA를 사용할 수 없습니다. check_env.py를 실행하세요.')
        if cfg['bf16'] and not torch.cuda.is_bf16_supported(including_emulation=False):
            raise RuntimeError('이 GPU는 bf16을 지원하지 않습니다. config.yaml에서 bf16을 false로 바꾸세요.')
        torch.cuda.reset_peak_memory_stats()
    else:
        torch.set_num_threads(2)

    set_seed(cfg['seed'])
    tokenizer = AutoTokenizer.from_pretrained(
        tokenizer_dir or cfg['model_name'], revision=cfg['revision'], token=False,
        local_files_only=bool(tokenizer_dir), padding_side='right')
    train_set = [tokenize(row, tokenizer, cfg['max_seq_len']) for row in train]
    val_set = [tokenize(row, tokenizer, cfg['max_seq_len']) for row in val]
    lora = dict(r=cfg['r'], lora_alpha=cfg['alpha'], lora_dropout=cfg['dropout'],
                bias='none', target_modules=TARGETS)
    if dry_run:
        from peft import LoraConfig, get_peft_model
        from transformers import Qwen3Config, Qwen3ForCausalLM
        tiny = Qwen3Config(vocab_size=len(tokenizer), hidden_size=32, intermediate_size=64,
                           num_hidden_layers=1, num_attention_heads=2, num_key_value_heads=1,
                           head_dim=16, tie_word_embeddings=True)
        model = get_peft_model(Qwen3ForCausalLM(tiny), LoraConfig(task_type='CAUSAL_LM', **lora))
    else:
        # Load the exact upstream snapshot, not an auto-substituted prequantized repo.
        from huggingface_hub import snapshot_download
        snapshot = snapshot_download(cfg['model_name'], revision=cfg['revision'], token=False,
                                     allow_patterns=['*.json', '*.safetensors', '*.txt', '*.jinja'])
        model, _ = FastLanguageModel.from_pretrained(
            model_name=snapshot, max_seq_length=cfg['max_seq_len'], load_in_4bit=True,
            dtype=torch.bfloat16 if cfg['bf16'] else torch.float16, use_exact_model_name=True)
        model = FastLanguageModel.get_peft_model(
            model, use_gradient_checkpointing='unsloth', random_state=cfg['seed'], **lora)
        model.peft_config['default'].base_model_name_or_path = cfg['model_name']
        model.peft_config['default'].revision = cfg['revision']
    model.config.use_cache = False
    args = TrainingArguments(
        output_dir=str(out if dry_run else checkpoints), use_cpu=dry_run, seed=cfg['seed'],
        per_device_train_batch_size=1 if dry_run else cfg['batch_size'],
        per_device_eval_batch_size=cfg['batch_size'],
        gradient_accumulation_steps=5 if dry_run else cfg['grad_accum'],
        max_steps=2 if dry_run else -1, num_train_epochs=cfg['epochs'],
        learning_rate=cfg['learning_rate'], optim='adamw_torch',
        bf16=not dry_run and cfg['bf16'], fp16=not dry_run and not cfg['bf16'],
        save_strategy='no' if dry_run else 'steps', save_steps=cfg['save_steps'],
        save_total_limit=2, logging_steps=1, logging_nan_inf_filter=False,
        eval_strategy='no' if dry_run else 'epoch', prediction_loss_only=True, report_to='none')

    def progress():
        peak = 0 if dry_run else torch.cuda.max_memory_allocated()
        return dict(train_seconds=prior['train_seconds'] + time.monotonic() - start,
                    peak_gpu_bytes=max(prior['peak_gpu_bytes'], peak))

    class CheckpointProgress(TrainerCallback):
        def on_save(self, args, state, control, **kwargs):
            path = checkpoints / f'checkpoint-{state.global_step}' / 'progress.json'
            write_json(path, progress())

    trainer = Trainer(
        model=model, args=args, train_dataset=train_set, eval_dataset=val_set or None,
        callbacks=[] if dry_run else [CheckpointProgress()],
        data_collator=DataCollatorForSeq2Seq(tokenizer, label_pad_token_id=IGNORE))
    out.mkdir(parents=True, exist_ok=True)
    if not dry_run:
        fingerprint.write_text(signature + '\n')
    start = time.monotonic()
    result = trainer.train(resume_from_checkpoint=str(previous) if previous else None)
    if not math.isfinite(result.training_loss) or (dry_run and result.global_step != 2):
        raise RuntimeError('학습 단계 또는 loss를 확인하세요.')
    log = dict(config_sha256=config_sha256, dry_run=dry_run,
               model='tiny-random-Qwen3' if dry_run else cfg['model_name'],
               revision=cfg['revision'], train_rows=len(train), val_rows=len(val),
               resumed_from=previous.name if previous else None,
               steps=result.global_step, history=trainer.state.log_history, **progress())
    if not dry_run:
        model.save_pretrained(out / 'adapter', safe_serialization=True)
        adapter_config = out / 'adapter/adapter_config.json'
        metadata = json.loads(adapter_config.read_text('utf-8'))
        # The loader may rewrite this field to the local HF cache path.
        metadata.update(base_model_name_or_path=cfg['model_name'], revision=cfg['revision'])
        write_json(adapter_config, metadata)
    write_json(out / 'train_log.json', log)
    print(f'{len(train)}개 · {result.global_step}스텝 · {out / "train_log.json"}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='무작위 소형 Qwen3로 CPU 10개, 2스텝 점검')
    mode.add_argument('--resume', action='store_true', help='가장 최근 체크포인트에서 재개')
    parser.add_argument('--root', type=Path, default=ROOT, help='config.yaml과 data/가 있는 묶음 폴더')
    parser.add_argument('--tokenizer-dir', type=Path, help='CPU 점검에 쓸 로컬 Qwen3 토크나이저')
    args = parser.parse_args()
    run(args.root.resolve(), args.dry_run, args.resume, args.tokenizer_dir)


if __name__ == '__main__':
    main()
