const configUrl = new URL("./site-config.json", document.currentScript?.src ?? window.location.href);

const copy = {
  pl: {
    documentTitle: "Planescape: Torment: Enhanced Edition — Pełne polskie audio",
    description: "Polskie głosy do Planescape: Torment Enhanced Edition. Poznaj fanowski projekt, pracownię audio i informacje o publikacji moda.",
    skipLink: "Przejdź do treści",
    brandLabel: "Planescape: Torment: Enhanced Edition — pełne polskie audio",
    brandTagline: "PEŁNE POLSKIE AUDIO",
    mainNavLabel: "Nawigacja główna",
    navProject: "Projekt",
    navStudio: "Pracownia audio",
    navSupport: "Wsparcie",
    languageLabel: "Wybór języka",
    navCta: "Poznaj projekt",
    heroImageAlt: "Malarska panorama mrocznego, fantastycznego miasta o zmierzchu",
    heroEyebrow: "NIEKOŃCZĄCA SIĘ OPOWIEŚĆ · POLSKI PROJEKT FANOWSKI",
    heroTitle: "Każdy głos<br>ma <em>swoją historię.</em>",
    heroLede: "Polskie nagrania do <i>Planescape: Torment Enhanced Edition</i> — tworzone z myślą o świecie, w którym każde słowo zostaje na dłużej.",
    heroPrimary: "Odkryj projekt",
    heroSecondary: "Zobacz pracownię audio",
    fanDisclaimer: "Fanowska inicjatywa dla polskiej wersji gry.<br>Niepowiązana z właścicielami praw do <i>Planescape: Torment</i>.",
    scrollCue: "POZNAJ OPOWIEŚĆ",
    projectKicker: "01 <span>·</span> O PROJEKCIE",
    projectTitle: "Powrót do Sigil<br><em>z polskim głosem.</em>",
    projectLead: "Projekt przygotowuje polskie nagrania dla polskiej wersji <i>Planescape: Torment Enhanced Edition</i>.",
    projectBody: "Każda kwestia powstaje z uważnością na tekst, nastrój i tożsamość mówiącej postaci. Celem jest doświadczenie, które pozwala na nowo zanurzyć się w jednej z najbardziej niezwykłych opowieści w grach.",
    repositoryLink: "Zobacz repozytorium projektu",
    featuresLabel: "Założenia projektu",
    featureTextTitle: "Polski tekst",
    featureTextBody: "Nagrania przygotowywane dla polskiej wersji gry.",
    featureVoiceTitle: "Głosy postaci",
    featureVoiceBody: "Pracownia pomaga dobierać i oceniać próbki głosowe.",
    featureModTitle: "Mod WeiDU",
    featureModBody: "Docelowo łatwy w instalacji dodatek do wersji Enhanced Edition.",
    studioArtLabel: "PRACOWNIA GŁOSÓW",
    studioArtCaption: "Tekst. Postać. Brzmienie.",
    studioStamp: "WARSZTAT<br>TWÓRCY",
    studioKicker: "02 <span>·</span> ZA KULISAMI",
    studioTitle: "Każda kwestia<br>zaczyna się <em>w pracowni.</em>",
    studioBody: "Dedykowane narzędzie pomaga przeglądać polskie kwestie, przypisywać próbki postaci, generować kandydackie nagrania i odsłuchiwać efekty. Pracuje lokalnie — to zaplecze twórcy, oddzielone od strony i gotowego moda.",
    studioStepOne: "Przeglądanie dialogów i postaci",
    studioStepTwo: "Dobór próbek i ustawień głosu",
    studioStepThree: "Odsłuch oraz przygotowanie paczki moda",
    studioLink: "Pracownia audio i instrukcja",
    studioNote: "Narzędzie uruchamia się lokalnie na komputerze twórcy. Nie jest częścią strony internetowej.",
    releaseKicker: "03 <span>·</span> MOD I INSTALACJA",
    releaseStatus: "INFORMACJE O PUBLIKACJI",
    releaseTitle: "Ścieżka do<br><em>nowego brzmienia.</em>",
    releaseBody: "Gotowy mod będzie udostępniony na Nexus Mods. Kiedy strona publikacji będzie dostępna, ten przycisk poprowadzi prosto do pobrania i instrukcji instalacji.",
    nexusButton: "Publikacja w przygotowaniu",
    releaseStepsLabel: "Kolejne etapy projektu",
    stageOneLabel: "ETAP 01",
    stageOneTitle: "Przygotowanie głosów",
    stageOneBody: "Dobór, generowanie i odsłuch kwestii.",
    stageOneStatus: "PRACA TWÓRCZA",
    stageTwoLabel: "ETAP 02",
    stageTwoTitle: "Pakowanie moda",
    stageTwoBody: "Instalator dla Planescape: Torment EE.",
    stageTwoStatus: "W PRZYGOTOWANIU",
    stageThreeLabel: "ETAP 03",
    stageThreeTitle: "Publikacja na Nexus Mods",
    stageThreeBody: "Opis, wymagania i pliki do pobrania.",
    stageThreeStatus: "WKRÓTCE",
    supportKicker: "04 <span>·</span> NIECH OPOWIEŚĆ TRWA",
    supportTitle: "Wspieraj <em>niezależną pracę.</em>",
    supportBody: "Jeśli chcesz pomóc w dalszym rozwoju projektu, możesz wesprzeć twórcę przez wybrany serwis. Każde wsparcie pomaga znaleźć czas na kolejne kwestie i dopracowanie moda.",
    supportServicesLabel: "Serwisy wsparcia",
    supportFootnote: "Wsparcie jest dobrowolne. Projekt można śledzić i wspierać również przez <a href=\"https://github.com/blodytrav3l3r/planescape-torment-polish-voices\" target=\"_blank\" rel=\"noopener noreferrer\">repozytorium GitHub</a>.",
    closingEyebrow: "PRZESZŁOŚĆ MOŻE SIĘ ZMIENIĆ",
    closingTitle: "Ale niektóre głosy<br><em>zostają z nami.</em>",
    closingButton: "Śledź projekt na GitHubie",
    footerDisclaimer: "<i>Planescape: Torment</i> jest znakiem i własnością jego właścicieli. Ta niezależna inicjatywa fanowska nie jest z nimi powiązana ani przez nich wspierana.",
    footerGithub: "GitHub",
    footerProjectName: "Głosy Sigil",
    footerSignoff: "Stworzone z szacunkiem do opowieści.",
    visitPage: "Odwiedź stronę",
    linkComingSoon: "Link wkrótce",
    nexusActive: "Zobacz mod na Nexus Mods",
    nexusStatusActive: "POBIERANIE I INSTRUKCJA"
  },
  en: {
    documentTitle: "Planescape: Torment: Enhanced Edition — Full Polish Audio",
    description: "Polish voice recordings for Planescape: Torment Enhanced Edition. Discover this fan project, its audio studio, and upcoming mod release.",
    skipLink: "Skip to content",
    brandLabel: "Planescape: Torment: Enhanced Edition — full Polish voice-over",
    brandTagline: "FULL POLISH VOICE-OVER",
    mainNavLabel: "Main navigation",
    navProject: "Project",
    navStudio: "Audio studio",
    navSupport: "Support",
    languageLabel: "Choose language",
    navCta: "Explore the project",
    heroImageAlt: "Painterly panorama of a dark fantasy city at dusk",
    heroEyebrow: "AN ENDLESS STORY · POLISH FAN PROJECT",
    heroTitle: "Every voice<br>has a <em>story.</em>",
    heroLede: "Polish recordings for <i>Planescape: Torment Enhanced Edition</i> — made for a world where every word lingers.",
    heroPrimary: "Explore the project",
    heroSecondary: "Visit the audio studio",
    fanDisclaimer: "A fan project for the Polish edition of the game.<br>Not affiliated with the rights holders of <i>Planescape: Torment</i>.",
    scrollCue: "DISCOVER THE STORY",
    projectKicker: "01 <span>·</span> THE PROJECT",
    projectTitle: "Return to Sigil<br><em>with Polish voices.</em>",
    projectLead: "This project is creating Polish voice recordings for the Polish edition of <i>Planescape: Torment Enhanced Edition</i>.",
    projectBody: "Every line is prepared with care for the text, mood, and identity of the character speaking. The goal is an experience that draws you back into one of gaming’s most extraordinary stories.",
    repositoryLink: "Explore the project repository",
    featuresLabel: "Project principles",
    featureTextTitle: "Polish dialogue",
    featureTextBody: "Recordings are being prepared for the Polish edition of the game.",
    featureVoiceTitle: "Character voices",
    featureVoiceBody: "The studio helps match and review voice samples.",
    featureModTitle: "WeiDU mod",
    featureModBody: "The goal is an easy-to-install add-on for the Enhanced Edition.",
    studioArtLabel: "VOICE STUDIO",
    studioArtCaption: "Text. Character. Voice.",
    studioStamp: "CREATOR’S<br>WORKSHOP",
    studioKicker: "02 <span>·</span> BEHIND THE SCENES",
    studioTitle: "Every line<br>begins <em>in the studio.</em>",
    studioBody: "A dedicated tool helps review Polish dialogue, assign character samples, generate draft recordings, and listen to the results. It runs locally as the creator’s workspace, separate from this website and the finished mod.",
    studioStepOne: "Browse dialogue and characters",
    studioStepTwo: "Choose voice samples and settings",
    studioStepThree: "Review audio and package the mod",
    studioLink: "Audio studio code and setup guide",
    studioNote: "The tool runs locally on the creator’s computer. It is not part of this website.",
    releaseKicker: "03 <span>·</span> MOD AND INSTALLATION",
    releaseStatus: "RELEASE INFORMATION",
    releaseTitle: "The path to<br><em>a new sound.</em>",
    releaseBody: "The finished mod is planned for release on Nexus Mods. Once its listing is live, this button will lead to the download and installation guide.",
    nexusButton: "Release in preparation",
    releaseStepsLabel: "Project milestones",
    stageOneLabel: "STAGE 01",
    stageOneTitle: "Preparing the voices",
    stageOneBody: "Selecting, generating, and reviewing dialogue recordings.",
    stageOneStatus: "IN PROGRESS",
    stageTwoLabel: "STAGE 02",
    stageTwoTitle: "Packaging the mod",
    stageTwoBody: "An installer for Planescape: Torment EE.",
    stageTwoStatus: "IN PREPARATION",
    stageThreeLabel: "STAGE 03",
    stageThreeTitle: "Nexus Mods release",
    stageThreeBody: "Description, requirements, and downloads.",
    stageThreeStatus: "COMING SOON",
    supportKicker: "04 <span>·</span> KEEP THE STORY ALIVE",
    supportTitle: "Support <em>independent work.</em>",
    supportBody: "If you’d like to help the project grow, you can support the creator through one of these services. Every contribution helps make time for more lines and polish the mod.",
    supportServicesLabel: "Ways to support",
    supportFootnote: "Support is optional. You can also follow the project and contribute through the <a href=\"https://github.com/blodytrav3l3r/planescape-torment-polish-voices\" target=\"_blank\" rel=\"noopener noreferrer\">GitHub repository</a>.",
    closingEyebrow: "THE PAST CAN CHANGE",
    closingTitle: "Some voices, though,<br><em>stay with us.</em>",
    closingButton: "Follow the project on GitHub",
    footerDisclaimer: "<i>Planescape: Torment</i> is a trademark owned by its respective rights holders. This independent fan project is not affiliated with or endorsed by them.",
    footerGithub: "GitHub",
    footerProjectName: "Sigil Voices",
    footerSignoff: "Made with respect for the story.",
    visitPage: "Visit page",
    linkComingSoon: "Coming soon",
    nexusActive: "View the mod on Nexus Mods",
    nexusStatusActive: "DOWNLOAD AND GUIDE"
  }
};

let currentLanguage = "pl";
let configuredLinks = {};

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
        if (action) action.textContent = copy[currentLanguage].visitPage;

        const releaseStatus = link.closest(".release-copy")?.querySelector("[data-i18n='releaseStatus']");
        if (releaseStatus) releaseStatus.textContent = copy[currentLanguage].nexusStatusActive;

        const buttonLabel = link.querySelector("[data-i18n='nexusButton']");
        if (buttonLabel) buttonLabel.textContent = copy[currentLanguage].nexusActive;
      });
  }
};

const setLanguage = (language) => {
  const selectedLanguage = copy[language] ? language : "pl";
  const strings = copy[selectedLanguage];
  currentLanguage = selectedLanguage;
  document.documentElement.lang = selectedLanguage;
  document.title = strings.documentTitle;

  const description = document.querySelector('[data-i18n-content="description"]');
  if (description) description.setAttribute("content", strings.description);

  document.querySelectorAll("[data-i18n]").forEach((element) => {
    const translated = strings[element.dataset.i18n];
    if (typeof translated === "string") element.innerHTML = translated;
  });

  document.querySelectorAll("[data-i18n-aria-label]").forEach((element) => {
    const translated = strings[element.dataset.i18nAriaLabel];
    if (typeof translated === "string") element.setAttribute("aria-label", translated);
  });

  document.querySelectorAll("[data-i18n-alt]").forEach((element) => {
    const translated = strings[element.dataset.i18nAlt];
    if (typeof translated === "string") element.alt = translated;
  });

  document.querySelectorAll("[data-language]").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.language === selectedLanguage));
  });

  document.querySelectorAll(".support-action").forEach((action) => {
    if (action.closest(".is-disabled")) action.textContent = strings.linkComingSoon;
  });

  applyLinks(configuredLinks);
};

document.querySelectorAll("[data-language]").forEach((button) => {
  button.addEventListener("click", () => setLanguage(button.dataset.language));
});

setLanguage("pl");

fetch(configUrl, { credentials: "same-origin" })
  .then((response) => response.ok ? response.json() : null)
  .then((config) => {
    configuredLinks = config?.links ?? {};
    applyLinks(configuredLinks);
  })
  .catch(() => {
    document.querySelectorAll(".support-action").forEach((action) => {
      action.textContent = copy[currentLanguage].linkComingSoon;
    });
  });

const year = document.querySelector("#year");
if (year) year.textContent = String(new Date().getFullYear());
