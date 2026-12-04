/* Tag SDK identifiers in C code blocks, like the keyword lists the LaTeX
 * version used. Pygments' C lexer marks SDK names as plain identifiers
 * (class "n") and only marks functions where they are defined, so:
 *   hfb_*_t           -> type       (same class as uint32_t)
 *   HFB_*             -> SDK constant or macro
 *   name followed by ( -> function call
 */
(function () {
  function nextToken(el) {
    var node = el.nextSibling;
    while (node && !node.textContent.trim())
      node = node.nextSibling;
    return node ? node.textContent.trim() : "";
  }

  function tag(root) {
    root.querySelectorAll(".highlight code span.n").forEach(function (el) {
      var name = el.textContent;
      if (/^hfb_\w+_t$/.test(name))
        el.className = "kt";
      else if (/^HFB_[A-Z0-9_]+$/.test(name))
        el.className = "hfb-const";
      else if (nextToken(el).charAt(0) === "(")
        el.className = "nf";
    });
  }

  // Material's instant navigation exposes document$; otherwise run on load.
  if (window.document$ && window.document$.subscribe)
    window.document$.subscribe(function () { tag(document); });
  else if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", function () { tag(document); });
  else
    tag(document);
})();
