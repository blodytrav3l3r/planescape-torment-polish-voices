const configUrl = new URL("./site-config.json", document.currentScript?.src ?? window.location.href);

const copy = {
  pl: {
    documentTitle: "Planescape: Torment: Enhanced Edition — Pełne polskie audio",
    description: "Polskie głosy generowane przez AI do Planescape: Torment Enhanced Edition. Poznaj fanowski projekt, pracownię audio i informacje o publikacji moda.",
    ogTitle: "Planescape: Torment: Enhanced Edition — Pełne polskie audio",
    ogImageAlt: "Mroczne miasto i portal z patynowanego metalu",
    locale: "pl_PL",
    skipLink: "Przejdź do treści",
    brandLabel: "Planescape: Torment: Enhanced Edition — pełne polskie audio",
    brandTagline: "PEŁNE POLSKIE AUDIO",
    mainNavLabel: "Nawigacja główna",
    navProject: "Projekt",
    navStudio: "Pracownia audio",
    navSupport: "Wsparcie",
    navDisplate: "Displate",
    quickNavLabel: "Szybkie przejście do sekcji",
    quickNavOpenLabel: "Otwórz menu sekcji",
    quickNavCloseLabel: "Zamknij menu sekcji",
    quickNavTop: "Wróć na górę",
    navGallery: "Galeria",
    navVideo: "Film",
    navAudioSamples: "Próbki audio",
    navReport: "Zgłoś błąd",
    navMod: "Mod i instalacja",
    languageLabel: "Wybór języka",
    menuOpenLabel: "Otwórz menu nawigacji",
    menuCloseLabel: "Zamknij menu nawigacji",
    navCta: "Poznaj projekt",
    heroImageAlt: "Malarska panorama Sigil z kamiennymi mostami i samotnym wędrowcem o zmierzchu",
    heroEyebrow: "NIEKOŃCZĄCA SIĘ OPOWIEŚĆ · POLSKI PROJEKT FANOWSKI",
    heroTitle: "Każdy głos<br>ma <em>swoją historię.</em>",
    heroLede: "Polskie nagrania do <i>Planescape: Torment Enhanced Edition</i> — tworzone z myślą o świecie, w którym każde słowo zostaje na dłużej.",
    aiDisclosure: "Używamy AI do generowania głosów.",
    heroPrimary: "Odkryj projekt",
    heroSecondary: "Zobacz pracownię audio",
    heroNexus: "Zobacz mod na Nexus Mods",
    reportQuickLink: "Chcesz zgłosić problem?",
    fanDisclaimer: "Fanowska inicjatywa dla polskiej wersji gry.<br>Niepowiązana z właścicielami praw do <i>Planescape: Torment</i>.",
    scrollCue: "POZNAJ OPOWIEŚĆ",
    projectKicker: "01 <span>·</span> O PROJEKCIE",
    projectTitle: "Powrót do Sigil<br><em>z polskim głosem.</em>",
    projectLead: "Projekt przygotowuje polskie nagrania dla polskiej wersji <i>Planescape: Torment Enhanced Edition</i>.",
    projectBody: "Każda kwestia powstaje z uważnością na tekst, nastrój i tożsamość mówiącej postaci. Celem jest doświadczenie, które pozwala na nowo zanurzyć się w jednej z najbardziej niezwykłych opowieści w grach.",
    projectCreditPrefix: "Projekt polskiego audio powstał dzięki modowi",
    projectCreditLink: "Planescape Torment AI voices",
    projectCreditSuffix: "autorstwa Neverdrak.",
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
    studioScreenshotAlt: "Zrzut Voice Studio w polskiej wersji interfejsu — postęp nagrań, silnik audio i widok dialogów.",
    studioScreenshotCaption: "Voice Studio — pełny pulpit w polskiej wersji językowej.",
    studioScreenshotOpen: "Otwórz pełny zrzut",
    studioStamp: "WARSZTAT<br>TWÓRCY",
    studioKicker: "02 <span>·</span> ZA KULISAMI",
    studioTitle: "Każda kwestia<br>zaczyna się <em>w pracowni.</em>",
    studioBody: "Dedykowane narzędzie pomaga przeglądać polskie kwestie, przypisywać próbki postaci, generować kandydackie nagrania i odsłuchiwać efekty. Pracuje lokalnie — to zaplecze twórcy, oddzielone od strony i gotowego moda.",
    studioStepOne: "Przeglądanie dialogów i postaci",
    studioStepTwo: "Dobór próbek i ustawień głosu",
    studioStepThree: "Odsłuch oraz przygotowanie paczki moda",
    studioLink: "Pracownia audio i instrukcja",
    studioNote: "Narzędzie uruchamia się lokalnie na komputerze twórcy. Nie jest częścią strony internetowej.",
    galleryKicker: "03 <span>·</span> MIGAWKI Z SIGIL",
    galleryTitle: "Świat, który<br><em>warto zobaczyć.</em>",
    galleryBody: "Zrzuty ekranu pokażą grę, polskie kwestie i gotowe brzmienie moda. Wybierz kadry, które najlepiej oddają atmosferę tej opowieści.",
    galleryLabel: "Galeria zrzutów ekranu",
    screenshotAlt: "Zrzut ekranu z polskiego moda do Planescape: Torment",
    screenshotPending: "Miejsce na zrzut ekranu",
    screenshotCaptionOne: "Sigil i jego mieszkańcy",
    screenshotCaptionTwo: "Rozmowy między planami",
    screenshotCaptionThree: "Głosy w świecie gry",
    videoKicker: "04 <span>·</span> ZOBACZ I POSŁUCHAJ",
    videoTitle: "Opowieść<br><em>w ruchu.</em>",
    videoBody: "Zobacz materiał o projekcie pełnego polskiego audio do Planescape: Torment.",
    videoPendingTitle: "Film w przygotowaniu",
    videoPendingBody: "Wkrótce pojawi się tu materiał wideo z projektu.",
    videoFallbackTitle: "Film o polskim audio",
    videoFallbackBody: "Jeśli odtwarzanie w tym oknie jest niedostępne, obejrzyj film na YouTube.",
    videoFallbackLink: "Obejrzyj na YouTube",
    youtubeTitle: "Film o polskim audio do Planescape: Torment",
    audioKicker: "05 <span>·</span> PRÓBKI GŁOSÓW",
    audioTitle: "Najpierw <em>posłuchaj.</em>",
    audioSamplesLabel: "Próbki polskiego audio",
    sampleNamelessLabel: "BEZIMIENNY · STRREF 303",
    sampleNamelessTitle: "Kim jesteś?",
    sampleMorteLabel: "MORTE · STRREF 24176",
    sampleMorteTitle: "Po co nam tyle wody?",
    sampleDakkonLabel: "DAKKON · STRREF 15018",
    sampleDakkonTitle: "Miasto zbudowane z drzwi",
    sampleAnnahLabel: "ANNAH · STRREF 61770",
    sampleAnnahTitle: "Cały czas sobą",
    sampleGraceLabel: "FALL-FROM-GRACE · STRREF 62645",
    sampleGraceTitle: "Wcielenie uratowało mu życie",
    sampleNordomLabel: "NORDOM · STRREF 61790",
    sampleNordomTitle: "Wiem, kto tam",
    sampleVhailorLabel: "VHAILOR · STRREF 56209",
    sampleVhailorTitle: "Pogoń za sprawiedliwością",
    sampleIgnusLabel: "IGNUS · STRREF 61845",
    sampleIgnusTitle: "Niech ogień popłynie ulicami",
    sampleBarkisLabel: "BARKIS · STRREF 10296",
    sampleBarkisTitle: "Barkis wspomina walkę",
    sampleEbbLabel: "EBB · STRREF 11182",
    sampleEbbTitle: "Ebb opowiada o portalach",
    sampleVrischikaLabel: "VRISZIKA · STRREF 50622",
    sampleVrischikaTitle: "Vriszika prezentuje magiczny przedmiot",
    samplePending: "Próbka audio pojawi się tutaj",
    audioPlayerLabel: "Próbka audio: {title}",
    reportKicker: "06 <span>·</span> POMÓŻ NAM POPRAWIAĆ",
    reportTitle: "Coś nie działa?<br><em>Daj nam znać.</em>",
    reportBody: "Zgłoszenia trafiają bezpośrednio do GitHuba. Wybierz formularz dla pracowni audio albo polskich nagrań.",
    reportFormsLabel: "Formularze zgłaszania błędów",
    appReportLabel: "PRACOWNIA AUDIO",
    appReportTitle: "Błąd w aplikacji",
    appReportBody: "Problemy z generowaniem, interfejsem, konfiguracją lub instalacją narzędzia.",
    appReportAction: "Zgłoś błąd aplikacji",
    audioReportLabel: "POLSKIE NAGRANIA",
    audioReportTitle: "Błąd w audio",
    audioReportBody: "Zgłoś brakującą kwestię, wymowę, przycięcie nagrania lub źle dobrany głos.",
    audioReportAction: "Zgłoś błąd audio",
    releaseKicker: "07 <span>·</span> MOD I INSTALACJA",
    releaseStatus: "DOSTĘPNY NA NEXUS MODS",
    releaseTitle: "Ścieżka do<br><em>nowego brzmienia.</em>",
    releaseBody: "Pobierz moda bezpośrednio z GitHub Releases albo sprawdź jego stronę i instrukcję instalacji na Nexus Mods.",
    downloadButton: "Pobierz mod 0.1.1",
    nexusButton: "Zobacz mod na Nexus Mods",
    releaseStepsLabel: "Kolejne etapy projektu",
    stageOneLabel: "ETAP 01",
    stageOneTitle: "Generowanie głosów AI",
    stageOneBody: "Lokalna pracownia tworzy i pozwala odsłuchiwać kwestie.",
    stageOneStatus: "W TOKU",
    stageTwoLabel: "ETAP 02",
    stageTwoTitle: "Pakowanie moda",
    stageTwoBody: "Odwracalny pakiet WeiDU dla Planescape: Torment EE.",
    stageTwoStatus: "W PRZYGOTOWANIU",
    stageThreeLabel: "ETAP 03",
    stageThreeTitle: "Publikacja na Nexus Mods",
    stageThreeBody: "Mod jest dostępny na stronie Nexus Mods.",
    stageThreeStatus: "OPUBLIKOWANO",
    supportKicker: "08 <span>·</span> NIECH OPOWIEŚĆ TRWA",
    supportTitle: "Wspieraj <em>niezależną pracę.</em>",
    supportBody: "Jeśli chcesz pomóc w dalszym rozwoju projektu, możesz wesprzeć twórcę przez wybrany serwis. Każde wsparcie pomaga znaleźć czas na kolejne kwestie i dopracowanie moda.",
    supportServicesLabel: "Serwisy wsparcia",
    paypalQrAlt: "Kod QR prowadzący do PayPal",
    patreonQrAlt: "Kod QR prowadzący do Patreon",
    supportQrAlt: "Kod QR prowadzący do profilu Buy Me a Coffee",
    kofiQrAlt: "Kod QR prowadzący do profilu Ko-fi",
    supportFootnote: "Wsparcie jest dobrowolne. Projekt można śledzić i wspierać również przez <a href=\"https://github.com/blodytrav3l3r/planescape-torment-polish-voices\" target=\"_blank\" rel=\"noopener noreferrer\">repozytorium GitHub</a>.",
    displateKicker: "09 <span>·</span> PRACE AUTORA",
    displateTitle: "Fantastyka na <em>metalowych plakatach.</em>",
    displateBody: "Poznaj wybrane grafiki i plakaty z mojego profilu Displate. Prezentowane prace zmieniają się losowo — kliknij wybraną, aby zobaczyć ją na Displate.",
    displateGridLabel: "Wybrane prace autora z profilu Displate",
    displateFallback: "Otwórz profil autora na Displate i zobacz wszystkie prace.",
    displateArtworkAction: "Zobacz plakat na Displate",
    displateShuffle: "Losuj inne prace",
    displateProfileCta: "Zobacz wszystkie moje prace",
    closingEyebrow: "PRZESZŁOŚĆ MOŻE SIĘ ZMIENIĆ",
    closingTitle: "Ale niektóre głosy<br><em>zostają z nami.</em>",
    closingButton: "Śledź projekt na GitHubie",
    footerDisclaimer: "<i>Planescape: Torment</i> jest znakiem i własnością jego właścicieli. Ta niezależna inicjatywa fanowska nie jest z nimi powiązana ani przez nich wspierana.",
    footerGithub: "GitHub",
    footerProjectName: "Głosy Sigil",
    footerVersionLabel: "Wersja strony",
    footerSignoff: "Stworzone z szacunkiem do opowieści.",
    visitPage: "Odwiedź stronę",
    linkComingSoon: "Link wkrótce",
    nexusActive: "Zobacz mod na Nexus Mods",
    nexusStatusActive: "DOSTĘPNY NA NEXUS MODS"
  },
  en: {
    documentTitle: "Planescape: Torment: Enhanced Edition — Full Polish Audio",
    description: "AI-generated Polish voices for Planescape: Torment Enhanced Edition. Discover this fan project, its audio studio, and upcoming mod release.",
    ogTitle: "Planescape: Torment: Enhanced Edition — Full Polish Audio",
    ogImageAlt: "A dark city and portal made of weathered metal",
    locale: "en_US",
    skipLink: "Skip to content",
    brandLabel: "Planescape: Torment: Enhanced Edition — full Polish voice-over",
    brandTagline: "FULL POLISH VOICE-OVER",
    mainNavLabel: "Main navigation",
    navProject: "Project",
    navStudio: "Audio studio",
    navSupport: "Support",
    navDisplate: "Displate",
    quickNavLabel: "Quick section navigation",
    quickNavOpenLabel: "Open section menu",
    quickNavCloseLabel: "Close section menu",
    quickNavTop: "Back to top",
    navGallery: "Gallery",
    navVideo: "Video",
    navAudioSamples: "Audio samples",
    navReport: "Report a problem",
    navMod: "Mod and installation",
    languageLabel: "Choose language",
    menuOpenLabel: "Open navigation menu",
    menuCloseLabel: "Close navigation menu",
    navCta: "Explore the project",
    heroImageAlt: "Painterly panorama of Sigil with stone bridges and a lone wanderer at dusk",
    heroEyebrow: "AN ENDLESS STORY · POLISH FAN PROJECT",
    heroTitle: "Every voice<br>has a <em>story.</em>",
    heroLede: "Polish recordings for <i>Planescape: Torment Enhanced Edition</i> — made for a world where every word lingers.",
    aiDisclosure: "We use AI to generate the voices.",
    heroPrimary: "Explore the project",
    heroSecondary: "Visit the audio studio",
    heroNexus: "View the mod on Nexus Mods",
    reportQuickLink: "Want to report a problem?",
    fanDisclaimer: "A fan project for the Polish edition of the game.<br>Not affiliated with the rights holders of <i>Planescape: Torment</i>.",
    scrollCue: "DISCOVER THE STORY",
    projectKicker: "01 <span>·</span> THE PROJECT",
    projectTitle: "Return to Sigil<br><em>with Polish voices.</em>",
    projectLead: "This project is creating Polish voice recordings for the Polish edition of <i>Planescape: Torment Enhanced Edition</i>.",
    projectBody: "Every line is prepared with care for the text, mood, and identity of the character speaking. The goal is an experience that draws you back into one of gaming’s most extraordinary stories.",
    projectCreditPrefix: "This Polish audio project was made possible by the",
    projectCreditLink: "Planescape Torment AI voices",
    projectCreditSuffix: "mod by Neverdrak.",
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
    studioScreenshotAlt: "Voice Studio screenshot in English — recording progress, audio engine and dialogue view.",
    studioScreenshotCaption: "Voice Studio — full dashboard in the English interface.",
    studioScreenshotOpen: "Open full screenshot",
    studioStamp: "CREATOR’S<br>WORKSHOP",
    studioKicker: "02 <span>·</span> BEHIND THE SCENES",
    studioTitle: "Every line<br>begins <em>in the studio.</em>",
    studioBody: "A dedicated tool helps review Polish dialogue, assign character samples, generate draft recordings, and listen to the results. It runs locally as the creator’s workspace, separate from this website and the finished mod.",
    studioStepOne: "Browse dialogue and characters",
    studioStepTwo: "Choose voice samples and settings",
    studioStepThree: "Review audio and package the mod",
    studioLink: "Audio studio code and setup guide",
    studioNote: "The tool runs locally on the creator’s computer. It is not part of this website.",
    galleryKicker: "03 <span>·</span> GLIMPSES OF SIGIL",
    galleryTitle: "A world<br><em>worth seeing.</em>",
    galleryBody: "Screenshots will show the game, its Polish dialogue, and the mod in action. Choose scenes that capture the atmosphere of this story.",
    galleryLabel: "Screenshots gallery",
    screenshotAlt: "Screenshot from the Polish Planescape: Torment mod",
    screenshotPending: "Screenshot slot",
    screenshotCaptionOne: "Sigil and its inhabitants",
    screenshotCaptionTwo: "Conversations across the planes",
    screenshotCaptionThree: "Voices inside the game world",
    videoKicker: "04 <span>·</span> WATCH AND LISTEN",
    videoTitle: "The story<br><em>in motion.</em>",
    videoBody: "Watch a feature about the full Polish audio project for Planescape: Torment.",
    videoPendingTitle: "Video in preparation",
    videoPendingBody: "A project video will appear here soon.",
    videoFallbackTitle: "A video about Polish audio",
    videoFallbackBody: "If playback is unavailable here, watch the video on YouTube.",
    videoFallbackLink: "Watch on YouTube",
    youtubeTitle: "Polish audio for Planescape: Torment — video",
    audioKicker: "05 <span>·</span> VOICE SAMPLES",
    audioTitle: "Listen <em>first.</em>",
    audioSamplesLabel: "Polish audio samples",
    sampleNamelessLabel: "THE NAMELESS ONE · STRREF 303",
    sampleNamelessTitle: "Who are you?",
    sampleMorteLabel: "MORTE · STRREF 24176",
    sampleMorteTitle: "Why do we need so much water?",
    sampleDakkonLabel: "DAKKON · STRREF 15018",
    sampleDakkonTitle: "A city built from doors",
    sampleAnnahLabel: "ANNAH · STRREF 61770",
    sampleAnnahTitle: "Always being yourself",
    sampleGraceLabel: "FALL-FROM-GRACE · STRREF 62645",
    sampleGraceTitle: "The incarnation saved his life",
    sampleNordomLabel: "NORDOM · STRREF 61790",
    sampleNordomTitle: "I know who is there",
    sampleVhailorLabel: "VHAILOR · STRREF 56209",
    sampleVhailorTitle: "The pursuit of justice",
    sampleIgnusLabel: "IGNUS · STRREF 61845",
    sampleIgnusTitle: "Let fire sweep through the streets",
    sampleBarkisLabel: "BARKIS · STRREF 10296",
    sampleBarkisTitle: "Barkis recalls a battle",
    sampleEbbLabel: "EBB · STRREF 11182",
    sampleEbbTitle: "Ebb tells a story about portals",
    sampleVrischikaLabel: "VRISCHIKA · STRREF 50622",
    sampleVrischikaTitle: "Vrischika presents a magical item",
    samplePending: "Audio sample will appear here",
    audioPlayerLabel: "Audio sample: {title}",
    reportKicker: "06 <span>·</span> HELP US IMPROVE",
    reportTitle: "Found a problem?<br><em>Let us know.</em>",
    reportBody: "Reports go straight to GitHub. Choose the form for the audio studio app or the Polish voice recordings.",
    reportFormsLabel: "Bug report forms",
    appReportLabel: "AUDIO STUDIO",
    appReportTitle: "App issue",
    appReportBody: "Problems with generation, the interface, configuration, or installing the tool.",
    appReportAction: "Report an app issue",
    audioReportLabel: "POLISH RECORDINGS",
    audioReportTitle: "Audio issue",
    audioReportBody: "Report a missing line, pronunciation issue, clipped recording, or mismatched voice.",
    audioReportAction: "Report an audio issue",
    releaseKicker: "07 <span>·</span> MOD AND INSTALLATION",
    releaseStatus: "AVAILABLE ON NEXUS MODS",
    releaseTitle: "The path to<br><em>a new sound.</em>",
    releaseBody: "Download the mod directly from GitHub Releases, or view its Nexus Mods page and installation guide.",
    downloadButton: "Download mod 0.1.1",
    nexusButton: "View the mod on Nexus Mods",
    releaseStepsLabel: "Project milestones",
    stageOneLabel: "STAGE 01",
    stageOneTitle: "AI voice generation",
    stageOneBody: "The local studio creates dialogue and lets the creator review it.",
    stageOneStatus: "IN PROGRESS",
    stageTwoLabel: "STAGE 02",
    stageTwoTitle: "Packaging the mod",
    stageTwoBody: "A reversible WeiDU package for Planescape: Torment EE.",
    stageTwoStatus: "IN PREPARATION",
    stageThreeLabel: "STAGE 03",
    stageThreeTitle: "Nexus Mods release",
    stageThreeBody: "The mod is available on Nexus Mods.",
    stageThreeStatus: "PUBLISHED",
    supportKicker: "08 <span>·</span> KEEP THE STORY ALIVE",
    supportTitle: "Support <em>independent work.</em>",
    supportBody: "If you’d like to help the project grow, you can support the creator through one of these services. Every contribution helps make time for more lines and polish the mod.",
    supportServicesLabel: "Ways to support",
    paypalQrAlt: "QR code linking to PayPal",
    patreonQrAlt: "QR code linking to Patreon",
    supportQrAlt: "QR code linking to the Buy Me a Coffee profile",
    kofiQrAlt: "QR code linking to the Ko-fi profile",
    supportFootnote: "Support is optional. You can also follow the project and contribute through the <a href=\"https://github.com/blodytrav3l3r/planescape-torment-polish-voices\" target=\"_blank\" rel=\"noopener noreferrer\">GitHub repository</a>.",
    displateKicker: "09 <span>·</span> CREATOR’S WORK",
    displateTitle: "Fantasy art on <em>metal posters.</em>",
    displateBody: "Explore selected artwork and posters from my Displate profile. Featured pieces change at random — select one to view it on Displate.",
    displateGridLabel: "Selected artwork from the creator’s Displate profile",
    displateFallback: "Open the creator’s Displate profile to explore all artwork.",
    displateArtworkAction: "View poster on Displate",
    displateShuffle: "Show different artwork",
    displateProfileCta: "Explore all my artwork",
    closingEyebrow: "THE PAST CAN CHANGE",
    closingTitle: "Some voices, though,<br><em>stay with us.</em>",
    closingButton: "Follow the project on GitHub",
    footerDisclaimer: "<i>Planescape: Torment</i> is a trademark owned by its respective rights holders. This independent fan project is not affiliated with or endorsed by them.",
    footerGithub: "GitHub",
    footerProjectName: "Sigil Voices",
    footerVersionLabel: "Website version",
    footerSignoff: "Made with respect for the story.",
    visitPage: "Visit page",
    linkComingSoon: "Coming soon",
    nexusActive: "View the mod on Nexus Mods",
    nexusStatusActive: "AVAILABLE ON NEXUS MODS"
  }
};

let currentLanguage = "pl";
let configuredLinks = {};
let siteConfig = {};

const menuToggle = document.querySelector("#menuToggle");
const topbar = document.querySelector(".topbar");
const quickNav = document.querySelector("#quickNav");
const quickNavToggle = document.querySelector("#quickNavToggle");
const quickNavMenu = document.querySelector("#quickNavMenu");
const quickNavHover = window.matchMedia("(hover: hover) and (pointer: fine)");
const setNavigationOpen = (isOpen) => {
  if (!menuToggle || !topbar) return;
  topbar.classList.toggle("menu-open", isOpen);
  menuToggle.setAttribute("aria-expanded", String(isOpen));
  menuToggle.setAttribute("aria-label", copy[currentLanguage][isOpen ? "menuCloseLabel" : "menuOpenLabel"]);
};

const setQuickNavOpen = (isOpen) => {
  if (!quickNav || !quickNavToggle || !quickNavMenu) return;
  quickNav.classList.toggle("is-open", isOpen);
  quickNavToggle.setAttribute("aria-expanded", String(isOpen));
  quickNavToggle.setAttribute("aria-label", copy[currentLanguage][isOpen ? "quickNavCloseLabel" : "quickNavOpenLabel"]);
  quickNavMenu.inert = !isOpen;
};

quickNavToggle?.addEventListener("click", (event) => {
  if (quickNavHover.matches && event.detail > 0) {
    setQuickNavOpen(true);
    return;
  }

  const isExpanded = quickNavToggle.getAttribute("aria-expanded") === "true";
  setQuickNavOpen(!isExpanded);
});

if (quickNavHover.matches) {
  quickNav?.addEventListener("pointerenter", () => setQuickNavOpen(true));
  quickNav?.addEventListener("pointerleave", () => {
    if (!quickNavMenu?.contains(document.activeElement)) setQuickNavOpen(false);
  });
}

quickNav?.addEventListener("focusin", (event) => {
  if (event.target !== quickNavToggle) setQuickNavOpen(true);
});
quickNav?.addEventListener("focusout", (event) => {
  if (!quickNav.contains(event.relatedTarget)) setQuickNavOpen(false);
});

document.addEventListener("click", (event) => {
  if (!quickNav?.contains(event.target)) setQuickNavOpen(false);
});

quickNavMenu?.querySelectorAll("a[href^='#']").forEach((link) => {
  link.addEventListener("click", () => {
    setQuickNavOpen(false);
    const targetHeading = document.querySelector(link.hash)?.querySelector("h1, h2");
    if (!targetHeading) return;
    targetHeading.setAttribute("tabindex", "-1");
    window.setTimeout(() => targetHeading.focus({ preventScroll: true }), 0);
  });
});

quickNav?.classList.add("is-visible");

menuToggle?.addEventListener("click", () => {
  setNavigationOpen(menuToggle.getAttribute("aria-expanded") !== "true");
});

document.querySelectorAll(".nav-links a").forEach((link) => {
  link.addEventListener("click", () => {
    const shouldMoveFocus = window.matchMedia("(max-width: 1080px)").matches && menuToggle?.getAttribute("aria-expanded") === "true";
    setNavigationOpen(false);
    if (!shouldMoveFocus) return;

    const targetHeading = document.querySelector(link.hash)?.querySelector("h1, h2");
    if (!targetHeading) return;
    targetHeading.setAttribute("tabindex", "-1");
    window.setTimeout(() => targetHeading.focus({ preventScroll: true }), 0);
  });
});

document.addEventListener("click", (event) => {
  if (!topbar?.contains(event.target)) setNavigationOpen(false);
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (quickNavToggle?.getAttribute("aria-expanded") === "true") {
    setQuickNavOpen(false);
    quickNavToggle.focus();
    return;
  }
  if (menuToggle?.getAttribute("aria-expanded") !== "true") return;
  setNavigationOpen(false);
  menuToggle.focus();
});

window.matchMedia("(min-width: 1081px)").addEventListener("change", (event) => {
  if (event.matches) setNavigationOpen(false);
});

const navigationLinks = [...document.querySelectorAll(".nav-links a, .quick-nav-menu a")];
if ("IntersectionObserver" in window) {
  const sectionObserver = new IntersectionObserver((entries) => {
    entries.filter((entry) => entry.isIntersecting).forEach((entry) => {
      navigationLinks.forEach((link) => {
        if (link.hash === `#${entry.target.id}`) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
      });
    });
  }, { rootMargin: "-30% 0px -60% 0px" });

  navigationLinks
    .map((link) => document.querySelector(link.hash))
    .filter(Boolean)
    .forEach((section) => sectionObserver.observe(section));
}

const localizedValue = (value, fallback) => {
  if (typeof value === "string") return value;
  if (value && typeof value === "object" && typeof value[currentLanguage] === "string") {
    return value[currentLanguage];
  }
  return fallback;
};

const safeAssetUrl = (fileName, pattern, directory) => {
  if (typeof fileName !== "string" || !pattern.test(fileName)) return null;
  return new URL(`./assets/${directory}/${encodeURIComponent(fileName)}`, window.location.href).href;
};

const normalizeDisplateArtwork = (artwork) => {
  if (!artwork || !/^\d{6,10}$/.test(artwork.id ?? "") || typeof artwork.title !== "string") return null;

  try {
    const imageUrl = new URL(artwork.imageUrl);
    if (imageUrl.origin !== "https://cdn.displate.com" || !/^\/artwork\/\d{4}-\d{2}-\d{2}\/[\da-f-]{36}\.jpg$/i.test(imageUrl.pathname)) return null;
    imageUrl.searchParams.set("speedsize", "w_480");
    return { id: artwork.id, title: artwork.title, imageUrl: imageUrl.href, featured: artwork.featured === true };
  } catch {
    return null;
  }
};

const createDisplateCard = (artwork) => {
  const card = document.createElement("article");
  card.className = "displate-card";

  const link = document.createElement("a");
  link.className = "displate-artwork-link";
  const artworkUrl = new URL(`https://displate.com/displate/${artwork.id}`);
  artworkUrl.searchParams.set("art", "5bfc245c989af");
  link.href = artworkUrl.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";

  const image = document.createElement("img");
  image.src = artwork.imageUrl;
  image.alt = "";
  image.loading = "lazy";
  image.decoding = "async";
  image.referrerPolicy = "strict-origin-when-cross-origin";

  const title = document.createElement("span");
  title.className = "displate-artwork-title";
  title.textContent = artwork.title;

  const action = document.createElement("span");
  action.className = "displate-artwork-action";
  action.textContent = copy[currentLanguage].displateArtworkAction;

  link.append(image, title, action);
  card.append(link);
  return card;
};

const applyDisplate = (artworks, showOtherWork = false) => {
  const grid = document.querySelector("#displateGrid");
  if (!grid) return;

  const validArtworks = (Array.isArray(artworks) ? artworks : [])
    .map(normalizeDisplateArtwork)
    .filter(Boolean);
  const featuredArtworks = validArtworks.filter((artwork) => artwork.featured).slice(0, 3);
  const otherArtworks = validArtworks.filter((artwork) => !artwork.featured);
  const shuffleButton = document.querySelector("#displateShuffle");
  if (shuffleButton) shuffleButton.hidden = otherArtworks.length === 0;
  const selectionPool = showOtherWork && otherArtworks.length > 0 ? otherArtworks : validArtworks;
  const randomArtworks = selectionPool
    .map((artwork) => ({ artwork, randomKey: Math.random() }))
    .sort((left, right) => left.randomKey - right.randomKey)
    .slice(0, 3)
    .map(({ artwork }) => artwork);
  const selectedArtworks = !showOtherWork && featuredArtworks.length === 3 ? featuredArtworks : randomArtworks;

  if (selectedArtworks.length === 0) return;
  grid.replaceChildren(...selectedArtworks.map(createDisplateCard));
};

const applyVideo = (videoId) => {
  const videoFrame = document.querySelector("#youtubeFrame");
  const videoPlaceholder = document.querySelector("#youtubePlaceholder");

  if (videoFrame && videoPlaceholder && /^[A-Za-z0-9_-]{11}$/.test(videoId ?? "")) {
    let iframe = videoFrame.querySelector("iframe");
    if (!iframe) {
      iframe = document.createElement("iframe");
      iframe.loading = "lazy";
      iframe.referrerPolicy = "strict-origin-when-cross-origin";
      iframe.allow = "encrypted-media; picture-in-picture; fullscreen";
      iframe.allowFullscreen = true;
      videoFrame.append(iframe);
      videoPlaceholder.hidden = true;
    }
    iframe.src = `https://www.youtube-nocookie.com/embed/${videoId}`;
    iframe.title = copy[currentLanguage].youtubeTitle;
  }
};

const applyScreenshots = (screenshots) => {
  document.querySelectorAll("[data-screenshot-slot]").forEach((figure, index) => {
    const entry = screenshots[index];
    const url = safeAssetUrl(entry?.file, /^[A-Za-z0-9][A-Za-z0-9._-]*\.(?:png|jpe?g|webp)$/i, "screenshots");
    if (!url) return;

    let image = figure.querySelector("img");
    if (!image) {
      image = document.createElement("img");
      image.loading = "lazy";
      image.decoding = "async";
      image.className = "screenshot-image";
      figure.querySelector(".screenshot-placeholder")?.replaceWith(image);
    }
    image.src = url;
    image.alt = localizedValue(entry.alt, copy[currentLanguage].screenshotAlt);

    const caption = figure.querySelector("figcaption");
    const defaultCaptionKey = ["screenshotCaptionOne", "screenshotCaptionTwo", "screenshotCaptionThree"][index];
    if (caption && entry.caption) caption.textContent = localizedValue(entry.caption, copy[currentLanguage][defaultCaptionKey]);
  });
};

const applyAudioSamples = (audioSamples) => {
  document.querySelectorAll("[data-audio-sample]").forEach((card, index) => {
    const entry = audioSamples[index];
    const url = safeAssetUrl(entry?.file, /^[A-Za-z0-9][A-Za-z0-9._-]*\.(?:mp3|wav|ogg|m4a|flac)$/i, "audio");
    if (!url) return;

    const player = card.querySelector("[data-audio-player]");
    if (!player) return;
    player.src = url;
    player.hidden = false;
    player.setAttribute("aria-label", copy[currentLanguage].audioPlayerLabel.replace("{title}", card.querySelector("h3")?.textContent ?? ""));
    const emptyState = card.querySelector(".sample-empty");
    if (emptyState) emptyState.hidden = true;
  });
};

const applyMedia = (config) => {
  applyVideo(config?.youtubeId);
  applyScreenshots(Array.isArray(config?.screenshots) ? config.screenshots : []);
  applyAudioSamples(Array.isArray(config?.audioSamples) ? config.audioSamples : []);
  applyDisplate(config?.displateArtworks);
};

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
        if (service === "nexus" && releaseStatus) releaseStatus.textContent = copy[currentLanguage].nexusStatusActive;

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
  if (menuToggle) menuToggle.setAttribute("aria-label", strings[menuToggle.getAttribute("aria-expanded") === "true" ? "menuCloseLabel" : "menuOpenLabel"]);
  if (quickNavToggle) quickNavToggle.setAttribute("aria-label", strings[quickNavToggle.getAttribute("aria-expanded") === "true" ? "quickNavCloseLabel" : "quickNavOpenLabel"]);

  document.querySelectorAll("[data-i18n-content]").forEach((element) => {
    const translated = strings[element.dataset.i18nContent];
    if (typeof translated === "string") element.setAttribute("content", translated);
  });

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

  document.querySelectorAll("[data-screenshot-pl][data-screenshot-en]").forEach((element) => {
    const source = element.dataset[selectedLanguage === "pl" ? "screenshotPl" : "screenshotEn"];
    const attribute = element.tagName === "IMG" ? "src" : "href";
    if (source && element.getAttribute(attribute) !== source) element.setAttribute(attribute, source);
  });

  document.querySelectorAll("[data-language]").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.language === selectedLanguage));
  });

  document.querySelectorAll(".support-action").forEach((action) => {
    if (action.closest(".is-disabled")) action.textContent = strings.linkComingSoon;
  });

  applyLinks(configuredLinks);
  applyMedia(siteConfig);
};

document.querySelectorAll("[data-language]").forEach((button) => {
  button.addEventListener("click", () => setLanguage(button.dataset.language));
});

document.querySelector("#displateShuffle")?.addEventListener("click", () => {
  applyDisplate(siteConfig.displateArtworks, true);
});

setLanguage("pl");

fetch(configUrl, { credentials: "same-origin", cache: "no-store" })
  .then((response) => response.ok ? response.json() : null)
  .then((config) => {
    siteConfig = config && typeof config === "object" ? config : {};
    configuredLinks = siteConfig.links ?? {};
    applyLinks(configuredLinks);
    applyMedia(siteConfig);
  })
  .catch(() => {
    document.querySelectorAll(".support-card.is-disabled .support-action").forEach((action) => {
      action.textContent = copy[currentLanguage].linkComingSoon;
    });
  });

const year = document.querySelector("#year");
if (year) year.textContent = String(new Date().getFullYear());
