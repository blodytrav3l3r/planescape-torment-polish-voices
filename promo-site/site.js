const configUrl = new URL("./site-config.json", document.currentScript?.src ?? window.location.href);

const applyLinks = (links) => {
  for (const [service, rawUrl] of Object.entries(links ?? {})) {
    if (typeof rawUrl !== "string" || !rawUrl.trim()) continue;

    let url;
    try {
      url = new URL(rawUrl);
    } catch {
      continue;
    }

    if (url.protocol !== "https:" || !url.hostname) continue;

    [...document.querySelectorAll("[data-link]")]
      .filter((link) => link.dataset.link === service)
      .forEach((link) => {
        link.href = url.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.removeAttribute("aria-disabled");
        link.removeAttribute("tabindex");
        link.classList.remove("is-disabled");
        const action = link.querySelector(".support-action");
        if (action) action.textContent = "Odwiedź stronę";
        const releaseLabel = link.querySelector(".release-label");
        if (releaseLabel) releaseLabel.textContent = "POBIERANIE I INSTRUKCJA";
        if (service === "nexus") link.textContent = "Zobacz mod na Nexus Mods ↗";
      });
  }
};

fetch(configUrl, { credentials: "same-origin" })
  .then((response) => response.ok ? response.json() : null)
  .then((config) => applyLinks(config?.links))
  .catch(() => {
    document.querySelectorAll(".support-action").forEach((action) => {
      action.textContent = "Link niedostępny";
    });
  });

const year = document.querySelector("#year");
if (year) year.textContent = String(new Date().getFullYear());
