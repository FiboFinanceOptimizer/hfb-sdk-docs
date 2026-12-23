/* Tag SDK identifiers in code blocks, like the keyword lists the LaTeX
 * version used. Pygments' lexers mark SDK names as plain identifiers
 * (class "n") and only mark functions where they are defined, so:
 *   hfb_*_t            -> type       (same class as uint32_t)
 *   HFB_*              -> SDK constant or macro
 *   name followed by ( -> function call
 * In C++ blocks (those containing "::"), the host API also gets:
 *   host types (Application, BookView, ...)      -> type
 *   enumerators (FpgaState::Paused, FpgaBook...) -> SDK constant
 */
(function () {
  // Types declared in the host application API, cpu/include/hfb.h.
  var HOST_TYPES = [
    "Application", "ApplicationConfig", "BookView", "CommandType", "CpuRisk",
    "CpuTime", "CpuWorker", "CpuWorkerMetrics", "CpuWorkerOptions",
    "EthernetConfig", "ExecutionParameters", "ExecutionReport", "FeedEndpoint",
    "FpgaConfiguration", "FpgaInstrument", "FpgaRequest", "FpgaSnapshotSource",
    "FpgaState", "FpgaStatus", "Instrument", "Level", "MarketChannel",
    "MarketChannels", "NetworkConfig", "OrderEntryConfig", "OrderId",
    "OrderRequest", "Origin", "RuntimeConfig", "RuntimeOptions",
    "SessionInstrument", "Side", "Submission", "SubmitCode", "TimeInForce",
    "TimerEvent", "TimerId", "TimestampDomain"
  ];
  // Of those, the enums whose members are written Type::Member.
  var HOST_ENUMS = [
    "CommandType", "FpgaSnapshotSource", "FpgaState", "Origin", "Side",
    "SubmitCode", "TimeInForce", "TimestampDomain"
  ];
  // Constants declared directly in the hfb namespace.
  var HOST_CONSTANTS = ["FpgaBook", "FpgaTrade", "max_session_instruments"];

  function sibling(el, step) {
    var node = el[step];
    while (node && !node.textContent.trim())
      node = node[step];
    return node;
  }

  function text(node) {
    return node ? node.textContent.trim() : "";
  }

  function tagHost(el) {
    var name = el.textContent;
    var prev = sibling(el, "previousSibling");
    var scope = text(prev) === "::" ? text(sibling(prev, "previousSibling")) : "";
    if (HOST_ENUMS.indexOf(scope) >= 0 || HOST_CONSTANTS.indexOf(name) >= 0) {
      el.className = "hfb-const";
      return true;
    }
    if (HOST_TYPES.indexOf(name) >= 0 && (scope === "" || scope === "hfb")) {
      el.className = "kt";
      return true;
    }
    return false;
  }

  function tag(root) {
    root.querySelectorAll(".highlight code").forEach(function (code) {
      var cpp = code.textContent.indexOf("::") >= 0;
      code.querySelectorAll("span.n, span.nc, span.no").forEach(function (el) {
        var name = el.textContent;
        if (cpp && tagHost(el))
          return;
        if (/^hfb_\w+_t$/.test(name))
          el.className = "kt";
        else if (/^HFB_[A-Z0-9_]+$/.test(name))
          el.className = "hfb-const";
        else if (el.classList.contains("n") && text(sibling(el, "nextSibling")).charAt(0) === "(")
          el.className = "nf";
      });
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
