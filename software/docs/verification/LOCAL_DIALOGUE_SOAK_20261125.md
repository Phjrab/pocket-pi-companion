# Local dialogue soak on the Pi desktop

Run the script from the checkout being tested in the Pi desktop session. Use the current private 2D and 3D asset roots and a prepared ASCII cache directory containing `index.json`. Set the five path variables below to the local assets, llama-server executable and GGUF. Each run needs a new output directory. The launcher settings for the owned model are CPU only, three threads, context 2048 and thinking disabled. Port 18080 must be free. The summary records the 40-character SHA from the archive root’s `SOURCE_COMMIT` file. For a checkout without that file, pass `--source-commit <40-character SHA>`. Neither mode requires Git on the target.

```sh
python3 software/scripts/soak_local_dialogue.py --profile smoke \
  --assets "$ASSETS_2D" --ascii-cache "$ASCII_CACHE" --three-d-assets "$ASSETS_3D" \
  --server "$LLAMA_SERVER" --model "$GGUF" --output /tmp/pocket-soak-smoke

python3 software/scripts/soak_local_dialogue.py --profile 30m \
  --assets "$ASSETS_2D" --ascii-cache "$ASCII_CACHE" --three-d-assets "$ASSETS_3D" \
  --server "$LLAMA_SERVER" --model "$GGUF" --output /tmp/pocket-soak-30m

python3 software/scripts/soak_local_dialogue.py --profile 2h \
  --assets "$ASSETS_2D" --ascii-cache "$ASCII_CACHE" --three-d-assets "$ASSETS_3D" \
  --server "$LLAMA_SERVER" --model "$GGUF" --output /tmp/pocket-soak-2h
```

The smoke runs one cycle. Timed profiles repeat cycles and rotate characters until the monotonic deadline, which starts after model readiness. Each cycle selects each mode, observes idle, sends a synthetic Korean prompt through the native chat controls, cancels the next request and retries. A single App and Tk interpreter stay alive throughout the measured run, including across cycle boundaries. Use `--verify-restart` on a separate smoke invocation to start a fresh App and Tk root in another process after the measurement window closes. The probe checks that the mode and character persisted and volatile memory is empty. It does not start rendering assets, model requests or audio. An in-flight request at the profile deadline is marked separately. The tool handles Ctrl+C and SIGTERM through the same cleanup path. It creates a fresh temporary settings and provider store, passes no hardware object, disables voice, and doesn't invoke the desktop keyboard or use the real settings or API key. The model process receives only locale, executable and library lookup variables plus offline settings. The tool terminates the model process it started and waits for observed Chromium child leaders after Tk closes.

For a short Mac or Linux check with Tk and no model, use the delayed loopback fixture. Without supplied 2D art this exercises the product placeholder renderer.

```sh
python3 software/scripts/soak_local_dialogue.py --profile smoke --mock --modes 2d --verify-restart \
  --output /tmp/pocket-soak-mock
```

| Output | Observed values and limits |
| --- | --- |
| `summary.json` | Profile, model vs fixture, elapsed time, full cycles, failed requests and errors. An optional `restart_verification` records the separate probe. |
| `events.jsonl` | Selected mode and character, phase intervals, widget feedback, full reply arrival, terminal widget and client worker completion times, and cancellation timing. The driver waits for the terminal display and an enabled Send button and preserves failed rows. Tk widget updates are measured in the UI thread. Compositor presentation is outside the measurement. First token is unavailable because the product request is non-streaming. Client cancellation cannot prove that the model stopped computing. |
| `phase` events | Idle and LLM windows are labelled separately. 2D/ASCII intervals are measured between Tk canvas image installs. Browser diagnostics provide count deltas over report windows and an average interval per render. Individual 3D frame timestamps and display refresh are unavailable. An LLM request shorter than a browser reporting window can produce no usable window. |
| `resources.jsonl` | Samples every two seconds. Linux `/proc` host CPU and app, owned llama-server, and Chromium tree CPU/RSS. Use `same_phase_as_previous` for CPU comparisons within a phase. Process CPU is per core and may exceed 100%. Summed tree RSS includes shared pages, and CPU omits children missing from either sample. Temperature comes from thermal zone 0. Raw throttle bitmask comes from `vcgencmd get_throttled`. Unavailable readings are JSON `null`. Short requests can finish between resource samples. |

The preceding Pi run on `4c38351` aborted after two cycles with `Tcl_AsyncDelete`. The revised harness removes in-process restarts and uses weak references in the Tk image measurement hook. A shortened timed test on Mac used the actual Tk loop, synthetic loopback responses and background resource sampling. It completed four cycles with one interpreter, no request errors and recorded image intervals. A separate smoke with `--verify-restart` restored the saved state in a distinct process with empty memory. The historical 2D → ASCII archive check at `a1f866b684383e6597bdd390657f569380ed9984` remains evidence for that revision. Full Pi durations require a new Pi run.
