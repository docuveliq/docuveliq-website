(() => {
  const input = document.querySelector('input[type="file"]');
  if (!input) return;
  const area = input.closest('.upload-box, .upload-area') || input.parentElement;
  const hint = document.createElement('p');
  hint.className = 'drop-hint';
  hint.textContent = 'Drag & drop files here, or paste copied files / images with Ctrl+V.';
  input.insertAdjacentElement('afterend', hint);
  area.classList.add('drop-enabled');

  function isFileDrag(e) {
    return e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files');
  }
  function accepts(file) {
    const rules = input.accept.split(',').map(x => x.trim().toLowerCase()).filter(Boolean);
    if (!rules.length) return true;
    return rules.some(rule => rule.startsWith('.') ? file.name.toLowerCase().endsWith(rule)
      : rule.endsWith('/*') ? file.type.toLowerCase().startsWith(rule.slice(0,-1))
      : file.type.toLowerCase() === rule);
  }
  function receive(files) {
    const incoming = Array.from(files);
    const valid = incoming.filter(accepts);
    if (!valid.length) {
      hint.textContent = 'No supported files found. Check the accepted file types.';
      return;
    }
    const dt = new DataTransfer();
    // Merge PDF appends new selections in its own change handler.
    if (input.multiple && input.id !== 'pdfFiles') {
      Array.from(input.files).forEach(f => dt.items.add(f));
    }
    (input.multiple ? valid : valid.slice(0,1)).forEach(f => dt.items.add(f));
    input.files = dt.files;
    input.dispatchEvent(new Event('change', {bubbles:true}));
    hint.textContent = valid.length < incoming.length ? 'Some unsupported files were skipped.' :
      'File added. Drag & drop or paste to add another selection.';
  }

  // Prevent the browser from opening a dropped file as a new page.
  // Capture file drags before the native file input handles them.
  document.addEventListener('dragover', e => {
    if (!isFileDrag(e)) return;
    e.preventDefault();
    const inside = area.contains(e.target);
    e.dataTransfer.dropEffect = inside ? 'copy' : 'none';
    area.classList.toggle('drop-active', inside);
  }, true);
  document.addEventListener('dragleave', e => {
    if (!e.relatedTarget || !area.contains(e.relatedTarget)) area.classList.remove('drop-active');
  }, true);
  document.addEventListener('drop', e => {
    if (!isFileDrag(e)) return;
    e.preventDefault();
    e.stopPropagation();
    area.classList.remove('drop-active');
    if (area.contains(e.target) && e.dataTransfer.files.length) {
      receive(e.dataTransfer.files);
    }
  }, true);
  document.addEventListener('dragend', () => area.classList.remove('drop-active'));
  document.addEventListener('paste', e => {
    const target = e.target;
    if (target && target.matches && target.matches('textarea, input:not([type=file]), [contenteditable=true]')) return;
    if (e.clipboardData && e.clipboardData.files.length) {
      e.preventDefault(); receive(e.clipboardData.files);
    }
  });
})();
