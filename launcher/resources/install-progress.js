(function (root) {
  "use strict";

  function componentPercent(completed, total) {
    const completedCount = Number(completed);
    const totalCount = Number(total);
    if (!Number.isFinite(completedCount) || !Number.isFinite(totalCount) || totalCount <= 0) return 0;
    return Math.max(0, Math.min(99, Math.round((completedCount / totalCount) * 100)));
  }

  root.PstInstallProgress = Object.freeze({ componentPercent });
})(globalThis);
