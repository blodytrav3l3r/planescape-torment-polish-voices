const configUrl = new URL("./site-config.json", document.currentScript?.src ?? window.location.href);

const copy = {
  pl: {
    documentTitle: "Planescape: Torment: Enhanced Edition — Pełne polskie audio",
    description: "darmowe polskie audio AI do Planescape: Torment EE — 14 303 kwestie, pobierz z GitHub",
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
    navCta: "Pobierz mod",
    heroImageAlt: "Malarska panorama Sigil z kamiennymi mostami i samotnym wędrowcem o zmierzchu",
    heroEyebrow: "NIEKOŃCZĄCA SIĘ OPOWIEŚĆ · POLSKI PROJEKT FANOWSKI",
    heroTitle: "Każdy głos<br>ma <em>swoją historię.</em>",
    heroLede: "Polskie nagrania do <i>Planescape: Torment Enhanced Edition</i> — tworzone z myślą o świecie, w którym każde słowo zostaje na dłużej.",
    heroPrimary: "Pobierz mod 0.1.1",
    heroSecondary: "Posłuchaj próbek",
    heroNexus: "Poznaj Voice Studio",
    reportQuickLink: "Chcesz zgłosić problem?",
    fanDisclaimer: "Fanowska inicjatywa dla polskiej wersji gry.<br>Niepowiązana z właścicielami praw do <i>Planescape: Torment</i>.",
    scrollCue: "POZNAJ OPOWIEŚĆ",
    projectKicker: "01 <span>·</span> O PROJEKCIE",
    projectTitle: "Powrót do Sigil<br><em>z polskim głosem.</em>",
    projectLead: "Projekt przygotowuje polskie nagrania dla polskiej wersji <i>Planescape: Torment Enhanced Edition</i>.",
    projectBody: "Każda kwestia powstaje z uważnością na tekst, nastrój i tożsamość mówiącej postaci. Celem jest doświadczenie, które pozwala na nowo zanurzyć się w jednej z najbardziej niezwykłych opowieści w grach.",
    voiceProcessTitle: "Jak powstają głosy",
    voiceProcessBody: "To bezpłatny projekt fanowski. Polskie głosy powstają przez syntezę mowy AI na podstawie dialogów, z angielskimi próbkami projektu PST AI Voices jako odniesieniem.",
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
    featureModBody: "Bezpłatny, odwracalny instalator dla Planescape: Torment EE.",
    studioArtLabel: "PRACOWNIA GŁOSÓW",
    studioArtCaption: "Tekst. Postać. Brzmienie.",
    studioScreenshotAlt: "Zrzut Voice Studio w polskiej wersji interfejsu — postęp nagrań, silnik audio i widok dialogów.",
    studioScreenshotCaption: "Voice Studio — pełny pulpit w polskiej wersji językowej.",
    studioScreenshotOpen: "Otwórz pełny zrzut",
    studioStamp: "WARSZTAT<br>TWÓRCY",
    studioKicker: "03 <span>·</span> ZA KULISAMI",
    studioTitle: "Każda kwestia<br>zaczyna się <em>w pracowni.</em>",
    studioBody: "Dedykowane narzędzie pomaga przeglądać polskie kwestie, przypisywać próbki postaci, generować kandydackie nagrania i odsłuchiwać efekty. Pracuje lokalnie — to zaplecze twórcy, oddzielone od strony i gotowego moda.",
    studioStepOne: "Przeglądanie dialogów i postaci",
    studioStepTwo: "Dobór próbek i ustawień głosu",
    studioStepThree: "Odsłuch oraz przygotowanie paczki moda",
    studioLink: "Pracownia audio i instrukcja",
    studioNote: "Narzędzie uruchamia się lokalnie na komputerze twórcy. Nie jest częścią strony internetowej.",
    galleryKicker: "04 <span>·</span> MIGAWKI Z SIGIL",
    galleryTitle: "Świat i <em>pracownia głosów.</em>",
    galleryBody: "Wybrane sceny z Planescape: Torment: Enhanced Edition.",
    galleryLabel: "Zrzuty z Planescape: Torment Enhanced Edition",
    galleryArtAlt: "Drużyna przechodzi obok ognistej kuźni w Planescape: Torment EE",
    galleryDialogueAlt: "Okno dialogu z Dustmanem w Planescape: Torment EE",
    galleryBattleAlt: "Starcie na ulicy Sigil w Planescape: Torment EE",
    screenshotCaptionOne: "Przy ognistej kuźni",
    screenshotCaptionTwo: "Rozmowa z Dustmanem",
    screenshotCaptionThree: "Starcie w Sigil",
    videoKicker: "05 <span>·</span> ZOBACZ I POSŁUCHAJ",
    videoTitle: "Opowieść<br><em>w ruchu.</em>",
    videoBody: "Zobacz materiał o projekcie pełnego polskiego audio do Planescape: Torment.",
    videoPendingTitle: "Film w przygotowaniu",
    videoPendingBody: "Wkrótce pojawi się tu materiał wideo z projektu.",
    videoFallbackTitle: "Film o polskim audio",
    videoFallbackBody: "Jeśli odtwarzanie w tym oknie jest niedostępne, obejrzyj film na YouTube.",
    videoFallbackLink: "Obejrzyj na YouTube",
    youtubeTitle: "Film o polskim audio do Planescape: Torment",
    audioKicker: "06 <span>·</span> PRÓBKI GŁOSÓW",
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
    reportKicker: "07 <span>·</span> POMÓŻ NAM POPRAWIAĆ",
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
    releaseKicker: "02 <span>·</span> MOD I INSTALACJA",
    releaseStatus: "WYDANIE 0.1.1 · POBIERANIE Z GITHUB",
    releaseTitle: "Ścieżka do<br><em>nowego brzmienia.</em>",
    releaseBody: "Pobierz bezpłatny mod fanowski 0.1.1 z GitHub Releases. Pobieranie na Nexus Mods jest obecnie niedostępne.",
    downloadButton: "Pobierz mod z GitHuba · 0.1.1",
    nexusButton: "Strona na Nexus Mods · pobieranie niedostępne",
    releaseFileDetailsLabel: "Dane pliku do pobrania",
    fileSizeLabel: "Rozmiar pliku",
    fileSizeValue: "1,73 GB",
    fileHashLabel: "SHA-256",
    requirementsLabel: "Wymagania:",
    requirementsBody: "Planescape: Torment Enhanced Edition z polskim plikiem dialog.tlk oraz instalator WeiDU.",
    installTitle: "Instalacja",
    installStepOne: "Wykonaj kopię zapasową folderu gry.",
    installStepTwo: "Rozpakuj archiwum do folderu Planescape: Torment EE.",
    installStepThree: "Uruchom setup-PST_PL_Voices.exe i wybierz grupy głosów.",
    releaseStepsLabel: "Kolejne etapy projektu",
    stageOneLabel: "ETAP 01",
    stageOneTitle: "14 303 polskie kwestie",
    stageOneBody: "Nagrania są gotowe do pobrania w paczce 0.1.1.",
    stageOneStatus: "GOTOWE",
    stageTwoLabel: "ETAP 02",
    stageTwoTitle: "Instalator WeiDU",
    stageTwoBody: "Wybierz grupy głosów podczas instalacji moda.",
    stageTwoStatus: "GOTOWE",
    stageThreeLabel: "ETAP 03",
    stageThreeTitle: "GitHub Releases",
    stageThreeBody: "Pełny mod 0.1.1 można pobrać bezpośrednio z GitHuba.",
    stageThreeStatus: "OPUBLIKOWANO",
    stageFourLabel: "ETAP 04",
    stageFourTitle: "Poprawki i kolejne wydania",
    stageFourBody: "Zgłoszenia graczy pomogą dopracować nagrania i przygotować aktualizacje.",
    stageFourStatus: "W TOKU",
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
    nexusActive: "Strona na Nexus Mods · pobieranie niedostępne",
    nexusStatusActive: "WYDANIE 0.1.1 · POBIERANIE Z GITHUB"
  },
  en: {
    documentTitle: "Planescape: Torment: Enhanced Edition — Full Polish Audio",
    description: "Free Polish AI voice-over for Planescape: Torment EE — 14,303 lines, download on GitHub.",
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
    navCta: "Download the mod",
    heroImageAlt: "Painterly panorama of Sigil with stone bridges and a lone wanderer at dusk",
    heroEyebrow: "AN ENDLESS STORY · POLISH FAN PROJECT",
    heroTitle: "Every voice<br>has a <em>story.</em>",
    heroLede: "Polish recordings for <i>Planescape: Torment Enhanced Edition</i> — made for a world where every word lingers.",
    heroPrimary: "Download mod 0.1.1",
    heroSecondary: "Listen to samples",
    heroNexus: "Explore Voice Studio",
    reportQuickLink: "Want to report a problem?",
    fanDisclaimer: "A fan project for the Polish edition of the game.<br>Not affiliated with the rights holders of <i>Planescape: Torment</i>.",
    scrollCue: "DISCOVER THE STORY",
    projectKicker: "01 <span>·</span> THE PROJECT",
    projectTitle: "Return to Sigil<br><em>with Polish voices.</em>",
    projectLead: "This project is creating Polish voice recordings for the Polish edition of <i>Planescape: Torment Enhanced Edition</i>.",
    projectBody: "Every line is prepared with care for the text, mood, and identity of the character speaking. The goal is an experience that draws you back into one of gaming’s most extraordinary stories.",
    voiceProcessTitle: "How the voices are made",
    voiceProcessBody: "This is a free fan-made mod. Polish dialogue is synthesized with AI speech technology, informed by English reference samples from the PST AI Voices project.",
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
    featureModBody: "A free, reversible installer for Planescape: Torment EE.",
    studioArtLabel: "VOICE STUDIO",
    studioArtCaption: "Text. Character. Voice.",
    studioScreenshotAlt: "Voice Studio screenshot in English — recording progress, audio engine and dialogue view.",
    studioScreenshotCaption: "Voice Studio — full dashboard in the English interface.",
    studioScreenshotOpen: "Open full screenshot",
    studioStamp: "CREATOR’S<br>WORKSHOP",
    studioKicker: "03 <span>·</span> BEHIND THE SCENES",
    studioTitle: "Every line<br>begins <em>in the studio.</em>",
    studioBody: "A dedicated tool helps review Polish dialogue, assign character samples, generate draft recordings, and listen to the results. It runs locally as the creator’s workspace, separate from this website and the finished mod.",
    studioStepOne: "Browse dialogue and characters",
    studioStepTwo: "Choose voice samples and settings",
    studioStepThree: "Review audio and package the mod",
    studioLink: "Audio studio code and setup guide",
    studioNote: "The tool runs locally on the creator’s computer. It is not part of this website.",
    galleryKicker: "04 <span>·</span> GLIMPSES OF SIGIL",
    galleryTitle: "The world and <em>the voice studio.</em>",
    galleryBody: "Selected scenes from Planescape: Torment: Enhanced Edition.",
    galleryLabel: "Planescape: Torment game screenshots",
    galleryArtAlt: "The party passes an infernal forge in Planescape: Torment EE",
    galleryDialogueAlt: "A dialogue window with the Dustman in Planescape: Torment EE",
    galleryBattleAlt: "A fight on a street in Sigil in Planescape: Torment EE",
    screenshotCaptionOne: "By the infernal forge",
    screenshotCaptionTwo: "A conversation with the Dustman",
    screenshotCaptionThree: "A battle in Sigil",
    videoKicker: "05 <span>·</span> WATCH AND LISTEN",
    videoTitle: "The story<br><em>in motion.</em>",
    videoBody: "Watch a feature about the full Polish audio project for Planescape: Torment.",
    videoPendingTitle: "Video in preparation",
    videoPendingBody: "A project video will appear here soon.",
    videoFallbackTitle: "A video about Polish audio",
    videoFallbackBody: "If playback is unavailable here, watch the video on YouTube.",
    videoFallbackLink: "Watch on YouTube",
    youtubeTitle: "Polish audio for Planescape: Torment — video",
    audioKicker: "06 <span>·</span> VOICE SAMPLES",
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
    reportKicker: "07 <span>·</span> HELP US IMPROVE",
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
    releaseKicker: "02 <span>·</span> MOD AND INSTALLATION",
    releaseStatus: "RELEASE 0.1.1 · DOWNLOAD ON GITHUB",
    releaseTitle: "The path to<br><em>a new sound.</em>",
    releaseBody: "Download the free fan-made mod 0.1.1 from GitHub Releases. Downloads on Nexus Mods are currently unavailable.",
    downloadButton: "Download mod from GitHub · 0.1.1",
    nexusButton: "Nexus Mods page · downloads unavailable",
    releaseFileDetailsLabel: "Download file details",
    fileSizeLabel: "File size",
    fileSizeValue: "1.73 GB",
    fileHashLabel: "SHA-256",
    requirementsLabel: "Requirements:",
    requirementsBody: "Planescape: Torment Enhanced Edition with the Polish dialog.tlk and a WeiDU installer.",
    installTitle: "Installation",
    installStepOne: "Back up your game folder.",
    installStepTwo: "Extract the archive into your Planescape: Torment EE folder.",
    installStepThree: "Run setup-PST_PL_Voices.exe and choose the voice groups.",
    releaseStepsLabel: "Project milestones",
    stageOneLabel: "STAGE 01",
    stageOneTitle: "14,303 Polish dialogue lines",
    stageOneBody: "The recordings are ready in the 0.1.1 archive.",
    stageOneStatus: "READY",
    stageTwoLabel: "STAGE 02",
    stageTwoTitle: "WeiDU installer",
    stageTwoBody: "Choose voice groups during installation.",
    stageTwoStatus: "READY",
    stageThreeLabel: "STAGE 03",
    stageThreeTitle: "GitHub Releases",
    stageThreeBody: "Download the complete 0.1.1 mod directly from GitHub.",
    stageThreeStatus: "PUBLISHED",
    stageFourLabel: "STAGE 04",
    stageFourTitle: "Fixes and future releases",
    stageFourBody: "Player feedback will help refine the recordings and guide updates.",
    stageFourStatus: "IN PROGRESS",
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
    nexusActive: "Nexus Mods page · downloads unavailable",
    nexusStatusActive: "RELEASE 0.1.1 · DOWNLOAD ON GITHUB"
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

quickNavToggle?.addEventListener("click", () => {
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
  if (!videoFrame) return;

  const iframe = videoFrame.querySelector("iframe");
  if (iframe) {
    iframe.title = copy[currentLanguage].youtubeTitle;
    return;
  }

  const videoPlaceholder = document.querySelector("#youtubePlaceholder");
  if (!videoPlaceholder || !/^[A-Za-z0-9_-]{11}$/.test(videoId ?? "")) return;

  const previewLink = videoPlaceholder.querySelector(".video-preview-link");
  if (!previewLink || previewLink.dataset.videoLoadBound === "true") return;
  previewLink.dataset.videoLoadBound = "true";
  previewLink.addEventListener("click", (event) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const player = document.createElement("iframe");
    player.loading = "eager";
    player.referrerPolicy = "strict-origin-when-cross-origin";
    player.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
    player.allowFullscreen = true;
    player.title = copy[currentLanguage].youtubeTitle;
    player.src = `https://www.youtube-nocookie.com/embed/${videoId}?autoplay=1&rel=0`;
    videoFrame.append(player);
    videoPlaceholder.hidden = true;
  });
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
    if (image.src !== url) image.src = url;
    const alt = localizedValue(entry.alt, copy[currentLanguage].screenshotAlt);
    if (image.alt !== alt) image.alt = alt;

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
    if (player.src !== url) player.src = url;
    player.hidden = false;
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

const updateLocalizedMedia = (config) => {
  applyVideo(config?.youtubeId);
  applyScreenshots(Array.isArray(config?.screenshots) ? config.screenshots : []);
  applyAudioSamples(Array.isArray(config?.audioSamples) ? config.audioSamples : []);
  document.querySelectorAll(".displate-artwork-action").forEach((action) => {
    action.textContent = copy[currentLanguage].displateArtworkAction;
  });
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
  const openGraphLocale = document.querySelector("meta[property='og:locale']");
  const alternateOpenGraphLocale = document.querySelector("meta[property='og:locale:alternate']");
  if (openGraphLocale) openGraphLocale.content = strings.locale;
  if (alternateOpenGraphLocale) alternateOpenGraphLocale.content = selectedLanguage === "pl" ? "en_US" : "pl_PL";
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
  updateLocalizedMedia(siteConfig);
};

document.querySelectorAll("[data-language]").forEach((button) => {
  button.addEventListener("click", () => {
    const language = button.dataset.language;
    setLanguage(language);
    try {
      localStorage.setItem("sigil-voices-language", language);
    } catch {
      // The selected language still works for this page view when storage is unavailable.
    }
  });
});

document.querySelector("#displateShuffle")?.addEventListener("click", () => {
  applyDisplate(siteConfig.displateArtworks, true);
});

let initialLanguage = new URLSearchParams(window.location.search).get("lang");
if (!copy[initialLanguage]) {
  try {
    initialLanguage = localStorage.getItem("sigil-voices-language");
  } catch {
    initialLanguage = "pl";
  }
}
setLanguage(initialLanguage);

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
