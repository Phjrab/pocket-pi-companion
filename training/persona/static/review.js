const form = document.querySelector('#review-form');

if (form) {
  const editor = form.querySelector('#editor');
  const edited = form.querySelector('#edited');
  const count = form.querySelector('#character-count');
  const candidates = Array.from(form.querySelectorAll('[data-candidate]'));

  function updateCount() {
    count.textContent = `${Array.from(edited.value.trim()).length}자 · `;
  }

  function editCandidate(candidate, replaceDraft = false) {
    if (replaceDraft || !editor.open || !edited.value.trim()) {
      edited.value = candidate.querySelector('.candidate-text').textContent;
      updateCount();
    }
    editor.open = true;
    edited.focus();
  }

  form.querySelector('#shortcuts').hidden = false;
  count.hidden = false;
  edited.addEventListener('input', updateCount);
  updateCount();

  for (const candidate of candidates) {
    const edit = candidate.querySelector('[data-edit]');
    edit.hidden = false;
    edit.addEventListener('click', () => editCandidate(candidate, true));
  }

  document.addEventListener('keydown', (event) => {
    const target = event.target instanceof Element ? event.target : document.body;
    if (event.defaultPrevented || event.isComposing || event.repeat ||
        event.ctrlKey || event.metaKey || event.altKey || event.shiftKey ||
        target.closest('input, textarea, select, [contenteditable]')) {
      return;
    }

    if (event.key.toLowerCase() === 'e') {
      event.preventDefault();
      editCandidate(target.closest('[data-candidate]') || candidates[0]);
      return;
    }

    const candidate = candidates[Number(event.key) - 1];
    const submitter = event.key.toLowerCase() === 'x'
      ? form.querySelector('[value="reject"]')
      : candidate?.querySelector('.choose');
    if (submitter) {
      event.preventDefault();
      form.requestSubmit(submitter);
    }
  });
}
