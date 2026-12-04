// Copy the rendered article to the clipboard for pasting into OneNote.
(function () {
  const article = document.querySelector('article');
  if (!article) return;

  const copy = document.getElementById('copy');
  if (copy) {
    copy.addEventListener('click', async () => {
      const html = article.innerHTML;
      const text = article.innerText;
      try {
        if (navigator.clipboard && window.ClipboardItem) {
          await navigator.clipboard.write([new ClipboardItem({
            'text/html': new Blob([html], { type: 'text/html' }),
            'text/plain': new Blob([text], { type: 'text/plain' })
          })]);
        } else {
          await navigator.clipboard.writeText(text);
        }
        copy.textContent = '已复制，可粘贴到 OneNote';
      } catch (error) {
        const area = document.createElement('textarea');
        area.value = text;
        document.body.appendChild(area);
        area.select();
        document.execCommand('copy');
        area.remove();
        copy.textContent = '已复制（纯文本）';
      }
    });
  }

  const print = document.getElementById('print');
  if (print) {
    print.addEventListener('click', () => window.print());
  }
})();
