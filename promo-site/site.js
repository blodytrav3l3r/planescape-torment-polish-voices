const configUrl = new URL("./site-config.json", document.currentScript?.src ?? window.location.href);

const waveformPeaks = {"drama3-annah-strref-61770.mp3":[0.002,0.096,0.309,0.291,0.155,0.575,0.416,0.156,0.421,0.357,0.203,0.123,0.265,0.271,0.454,0.541,0.256,0.348,0.382,0.304,0.211,0.046,0.023,0.338,0.703,0.648,0.177,0.493,0.416,0.302,0.246,0.092,0.028,0.392,0.518,0.454,0.325,0.35,0.219,0.063,0.172,0.398,0.417,0.128,0.048,0.01,0.01,0.019,0.032,0.007,0.007,0.005,0.005,0.004,0.003,0.003,0.003,0.002,0.259,0.432,0.422,0.392,0.736,0.783,0.304,0.402,0.629,0.438,0.162,0.461,0.455,0.15,0.441,0.453,0.482,1.0,0.905,0.379,0.077,0.023,0.009,0.186,0.369,0.168,0.282,0.394,0.359,0.07,0.054,0.597,0.607,0.545,0.406,0.312,0.663,0.715,0.464,0.127,0.547,0.715,0.796,0.231,0.107,0.132,0.011,0.222,0.242,0.271,0.111,0.054,0.025,0.004,0.002,0.001,0.0,0.0,0.0,0.0,0.0,0.0],"drama3-barkis-strref-10296.mp3":[0.743,0.249,0.925,1.0,0.68,0.493,0.578,0.629,0.5,0.488,0.524,0.861,0.59,0.507,0.298,0.927,0.661,0.692,0.339,0.88,0.738,0.397,0.016,0.646,0.794,0.778,0.62,0.498,0.538,0.619,0.689,0.59,0.575,0.603,0.488,0.287,0.121,0.793,0.011,0.815,0.75,0.603,0.569,0.735,0.734,0.253,0.88,0.512,0.562,0.557,0.468,0.41,0.053,0.935,0.8,0.665,0.501,0.693,0.573,0.61,0.666,0.491,0.627,0.498,0.033,0.818,0.933,0.566,0.575,0.778,0.187,0.739,0.615,0.642,0.566,0.455,0.281,0.896,0.257,0.892,0.731,0.65,0.488,0.758,0.82,0.546,0.761,0.634,0.494,0.991,0.734,0.599,0.588,0.683,0.586,0.555,0.416,0.356,0.877,0.561,0.623,0.713,0.641,0.434,0.601,0.649,0.719,0.636,0.573,0.533,0.357,0.058,0.783,0.634,0.727,0.54,0.603,0.485,0.35,0.314],"drama3-dakkon-strref-15018.mp3":[0.143,0.601,1.0,0.994,0.516,0.046,0.029,0.079,0.735,0.687,0.359,0.037,0.036,0.986,0.961,0.436,0.743,0.439,0.077,0.039,0.033,0.852,0.813,0.162,0.285,0.648,0.648,0.464,0.163,0.178,0.093,0.348,0.487,0.667,0.764,0.451,0.752,0.681,0.281,0.381,0.363,0.363,0.412,0.177,0.027,0.006,0.05,0.044,0.002,0.195,0.163,0.067,0.09,0.098,0.085,0.12,0.076,0.157,0.201,0.083,0.235,0.136,0.047,0.021,0.005,0.002,0.002,0.002,0.002,0.002,0.002,0.002,0.002,0.001,0.001,0.001,0.002,0.289,0.134,0.286,0.168,0.197,0.192,0.547,0.446,0.037,0.06,0.752,0.833,0.82,0.651,0.09,0.22,0.651,0.768,0.644,0.587,0.692,0.346,0.275,0.257,0.083,0.108,0.076,0.726,0.426,0.194,0.127,0.122,0.081,0.06,0.091,0.059,0.018,0.003,0.001,0.0,0.0,0.0,0.0],"drama3-ebb-strref-11182.mp3":[0.633,0.511,0.681,0.553,0.427,0.432,0.058,0.566,0.525,0.493,0.638,0.38,0.781,0.507,0.464,0.39,0.496,0.832,0.458,0.537,0.313,0.555,0.737,0.463,0.54,0.561,0.492,0.444,0.556,0.63,1.0,0.443,0.424,0.743,0.42,0.554,0.57,0.561,0.453,0.449,0.574,0.476,0.379,0.677,0.519,0.56,0.672,0.531,0.917,0.736,0.535,0.609,0.273,0.684,0.555,0.683,0.335,0.088,0.588,0.579,0.593,0.237,0.803,0.864,0.693,0.367,0.298,0.648,0.811,0.982,0.563,0.623,0.499,0.968,0.519,0.518,0.526,0.434,0.499,0.773,0.472,0.659,0.594,0.36,0.65,0.799,0.576,0.635,0.475,0.32,0.149,0.829,0.625,0.486,0.473,0.82,0.547,0.876,0.485,0.471,0.589,0.482,0.717,0.436,0.587,0.622,0.549,0.706,0.634,0.581,0.687,0.829,0.604,0.5,0.941,0.423,0.617,0.686,0.68,0.367],"drama3-grace-strref-62645.mp3":[0.048,0.518,0.518,0.496,0.173,0.156,0.043,0.644,0.649,0.79,1.0,0.802,0.593,0.64,0.387,0.677,0.848,0.574,0.012,0.433,0.442,0.072,0.077,0.21,0.186,0.143,0.044,0.014,0.042,0.051,0.02,0.005,0.008,0.012,0.007,0.003,0.003,0.002,0.002,0.001,0.002,0.005,0.228,0.129,0.66,0.473,0.329,0.568,0.533,0.443,0.138,0.072,0.404,0.146,0.368,0.526,0.713,0.521,0.026,0.182,0.191,0.533,0.46,0.143,0.421,0.45,0.071,0.059,0.042,0.036,0.107,0.466,0.475,0.291,0.404,0.413,0.256,0.223,0.205,0.174,0.137,0.125,0.137,0.003,0.325,0.41,0.52,0.545,0.13,0.078,0.362,0.254,0.414,0.432,0.351,0.222,0.264,0.262,0.218,0.196,0.187,0.152,0.073,0.166,0.16,0.025,0.015,0.046,0.204,0.173,0.158,0.116,0.052,0.004,0.002,0.001,0.0,0.0,0.0,0.0],"drama3-ignus-strref-61845.mp3":[0.085,0.606,0.678,0.593,0.282,0.615,0.428,0.514,0.478,0.414,0.561,0.606,0.268,0.138,0.1,0.083,0.012,0.001,0.0,0.0,0.0,0.0,0.0,0.009,0.164,0.439,0.642,0.376,0.537,0.409,0.004,0.422,0.469,0.465,0.041,0.012,0.306,0.152,0.163,0.354,0.251,0.328,0.361,0.245,0.269,0.434,0.191,0.17,0.069,0.014,0.001,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.006,0.662,0.578,0.737,0.684,0.765,0.302,0.302,0.208,1.0,0.549,0.094,0.002,0.245,0.908,0.869,0.737,0.174,0.741,0.818,0.474,0.315,0.048,0.957,0.555,0.163,0.485,0.785,0.792,0.573,0.536,0.37,0.036,0.908,0.688,0.486,0.131,0.002,0.182,0.133,0.907,0.969,0.46,0.008,0.751,0.792,0.861,0.592,0.067,0.21,0.313,0.472,0.403,0.268,0.259,0.187,0.082,0.011,0.0,0.0,0.0,0.0],"drama3-morte-strref-24176.mp3":[0.228,0.271,0.899,0.813,0.608,0.106,0.042,0.335,0.517,0.472,0.24,0.089,0.045,0.015,0.006,0.011,0.011,0.013,0.026,0.001,0.619,0.877,0.55,0.159,0.118,0.747,0.636,0.683,0.773,0.721,0.463,0.509,0.685,0.603,0.058,0.104,0.677,0.691,0.439,0.247,0.645,0.83,0.551,0.611,0.611,0.391,0.879,0.983,0.137,0.581,0.813,0.661,0.065,0.223,0.581,0.517,0.277,0.841,1.0,0.762,0.798,0.535,0.108,0.164,0.143,0.1,0.05,0.041,0.019,0.001,0.002,0.002,0.002,0.003,0.004,0.004,0.007,0.014,0.002,0.811,0.928,0.874,0.622,0.398,0.332,0.31,0.218,0.251,0.741,0.772,0.265,0.376,0.269,0.588,0.582,0.402,0.392,0.276,0.149,0.048,0.198,0.621,0.447,0.077,0.041,0.672,0.935,0.535,0.306,0.15,0.078,0.042,0.022,0.011,0.001,0.0,0.0,0.0,0.0,0.0],"drama3-nameless-one-strref-303.mp3":[0.056,0.101,0.071,0.143,0.181,0.171,0.231,0.229,0.193,0.144,0.189,0.199,0.257,0.31,0.345,0.311,0.459,0.356,0.285,0.417,0.3,0.256,0.272,0.265,0.269,0.299,0.291,0.327,0.325,0.269,0.244,0.227,0.241,0.258,0.407,0.357,0.4,0.47,0.595,0.591,0.586,0.641,0.731,0.601,0.591,0.497,0.508,0.429,0.36,0.307,0.086,0.052,0.044,0.055,0.074,0.046,0.044,0.042,0.035,0.013,0.004,0.006,0.012,0.099,0.111,0.358,0.536,0.809,1.0,0.878,0.843,0.484,0.429,0.372,0.233,0.208,0.066,0.067,0.101,0.096,0.142,0.213,0.213,0.263,0.318,0.259,0.259,0.276,0.341,0.193,0.228,0.21,0.243,0.184,0.123,0.106,0.068,0.043,0.033,0.015,0.006,0.001,0.001,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0],"drama3-nordom-strref-61790.mp3":[0.112,0.155,0.899,0.971,0.82,0.468,0.239,0.109,0.073,0.029,0.493,0.396,0.134,0.035,0.218,0.26,0.086,0.098,0.054,0.017,0.004,0.002,0.002,0.002,0.002,0.002,0.002,0.408,0.968,0.498,0.097,0.384,0.286,0.201,0.064,0.009,0.004,0.001,0.002,0.002,0.002,0.002,0.001,0.002,0.003,0.005,0.007,0.009,0.01,0.008,0.005,0.002,0.047,1.0,0.681,0.767,0.677,0.365,0.513,0.358,0.169,0.142,0.451,0.505,0.693,0.741,0.488,0.601,0.277,0.056,0.045,0.33,0.283,0.094,0.445,0.643,0.395,0.119,0.3,0.342,0.469,0.191,0.07,0.017,0.017,0.078,0.71,0.687,0.853,0.706,0.273,0.117,0.45,0.745,0.795,0.415,0.202,0.072,0.314,0.131,0.07,0.02,0.538,0.458,0.143,0.087,0.102,0.052,0.012,0.017,0.038,0.045,0.032,0.009,0.002,0.001,0.0,0.0,0.0,0.0],"drama3-vhailor-strref-56209.mp3":[0.183,0.982,0.845,0.507,0.481,0.359,0.082,0.2,0.122,1.0,0.809,0.421,0.277,0.856,0.55,0.067,0.262,0.641,0.124,0.121,0.742,0.645,0.552,0.324,0.231,0.179,0.147,0.144,0.145,0.348,0.261,0.191,0.176,0.152,0.043,0.413,0.38,0.08,0.267,0.503,0.441,0.182,0.182,0.195,0.153,0.077,0.572,0.27,0.053,0.128,0.08,0.354,0.367,0.356,0.379,0.227,0.331,0.292,0.182,0.1,0.136,0.211,0.134,0.374,0.482,0.249,0.205,0.249,0.291,0.258,0.318,0.186,0.212,0.11,0.122,0.092,0.042,0.042,0.044,0.031,0.034,0.022,0.018,0.018,0.151,0.112,0.047,0.137,0.108,0.14,0.314,0.323,0.196,0.253,0.358,0.265,0.164,0.201,0.237,0.225,0.322,0.221,0.056,0.199,0.146,0.093,0.082,0.123,0.104,0.081,0.042,0.031,0.023,0.018,0.017,0.015,0.01,0.0,0.0,0.0],"drama3-vrischika-strref-50622.mp3":[0.708,0.475,0.62,0.541,0.482,0.452,0.578,0.55,0.587,0.11,0.499,0.439,0.526,0.502,0.385,0.289,0.271,0.895,0.6,0.391,0.477,0.563,0.674,0.532,0.656,0.541,0.533,0.548,0.608,0.519,0.432,0.076,0.515,0.504,0.675,0.544,0.528,0.479,0.556,0.516,0.415,0.47,0.417,0.22,0.193,0.619,0.735,0.651,0.577,0.697,0.493,0.562,0.514,0.206,0.0,0.845,0.807,0.684,0.446,0.686,0.341,0.479,0.139,0.897,0.815,0.933,0.833,0.511,0.52,0.153,0.917,0.789,0.668,0.667,0.614,0.697,0.874,0.602,0.674,0.1,0.933,0.943,0.755,0.943,0.33,0.689,0.375,0.792,0.39,1.0,0.617,0.9,0.848,0.596,0.596,0.591,0.813,0.662,0.768,0.584,0.121,0.027,0.982,0.689,0.773,0.563,0.539,0.663,0.888,0.886,0.752,0.973,0.856,0.92,0.811,0.822,0.728,0.869,0.485,0.255]};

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
    navShare: "Podaj dalej",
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
    heroSupport: "Wesprzyj projekt",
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
    localVideoKicker: "PODGLĄD Z PLIKU",
    localVideoBody: "YouTube wymaga adresu strony HTTP(S). Otwórz wersję online, aby odtwarzać film wbudowany na stronie.",
    localVideoSiteAction: "Otwórz wersję online",
    localVideoYoutubeAction: "Otwórz na YouTube",
    youtubeTitle: "Film o polskim audio do Planescape: Torment",
    audioKicker: "06 <span>·</span> PRÓBKI GŁOSÓW",
    audioTitle: "Najpierw <em>posłuchaj.</em>",
    audioSamplesLabel: "Próbki polskiego audio",
    playSample: "Odtwórz",
    pauseSample: "Wstrzymaj",
    seekSample: "Pozycja nagrania",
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
    releaseBody: "Pobierz bezpłatny mod fanowski 0.1.1 bezpośrednio z GitHub Releases.",
    downloadButton: "Pobierz mod z GitHuba · 0.1.1",
    nexusButton: "Strona moda na Nexus Mods",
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
    stageThreeTitle: "Wydanie moda 0.1.1",
    stageThreeBody: "Pełna paczka jest opublikowana w GitHub Releases.",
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
    shareKicker: "PODAJ DALEJ",
    shareBody: "Ikona otworzy formularz albo pobierze grafikę i skopiuje tekst posta.",
    shareGroupLabel: "Udostępnij projekt w serwisie społecznościowym",
    shareInstagramLabel: "Pobierz grafikę, skopiuj tekst posta i otwórz Instagram",
    shareFacebookLabel: "Udostępnij projekt na Facebooku",
    shareTikTokLabel: "Pobierz grafikę, skopiuj tekst posta i otwórz TikToka",
    sharePinterestLabel: "Udostępnij przez Pinterest",
    shareSnapchatLabel: "Udostępnij przez Snapchat",
    shareWeChatLabel: "Pobierz grafikę, skopiuj tekst posta i otwórz WeChat",
    shareDouyinLabel: "Pobierz grafikę, skopiuj tekst posta i otwórz Douyin",
    shareBilibiliLabel: "Pobierz grafikę, skopiuj tekst posta i otwórz Bilibili",
    shareWeiboLabel: "Udostępnij przez Weibo",
    shareXLabel: "Udostępnij przez X",
    shareWhatsAppLabel: "Udostępnij przez WhatsApp",
    shareTelegramLabel: "Udostępnij przez Telegram",
    shareRedditLabel: "Udostępnij przez Reddit",
    shareLinkedInLabel: "Udostępnij projekt na LinkedIn",
    shareCopyLabel: "Kopiuj link do projektu",
    shareDataTitle: "Polskie głosy do Planescape: Torment",
    shareDataText: "Poznaj fanowski projekt polskiego audio do Planescape: Torment EE.",
    shareGraphicPath: "./assets/social-promo-pl.jpg",
    shareGraphicUrl: "https://blodytrav3l3r.github.io/planescape-torment-polish-voices/assets/social-promo-pl.jpg",
    shareGraphicFile: "planescape-torment-polish-voices-pl.jpg",
    ogPromoImageAlt: "Plakat fanowskiego polskiego audio do Planescape: Torment EE z oryginalnym logo gry i polską flagą.",
    sharePostInstagram: "Każdy głos ma swoją historię. Posłuchaj 14 303 polskich kwestii do Planescape: Torment EE — bezpłatnego projektu fanowskiego.",
    sharePostTikTok: "Sigil po polsku? 14 303 kwestie w fanowskim modzie do Planescape: Torment EE. Posłuchaj próbek.",
    sharePostPinterest: "14 303 polskie kwestie do Planescape: Torment EE. Bezpłatny fanowski mod z próbkami audio.",
    sharePostWeChat: "Poznaj bezpłatny fanowski projekt polskiego audio do Planescape: Torment EE — 14 303 kwestie dialogowe.",
    sharePostDouyin: "Planescape: Torment EE po polsku — 14 303 kwestie stworzone z użyciem syntezy AI. Fanowski projekt.",
    sharePostBilibili: "Planescape: Torment EE z polskim audio: 14 303 kwestie, próbki głosów i bezpłatny fanowski mod.",
    sharePostWeibo: "Każdy głos ma swoją historię — 14 303 polskie kwestie do Planescape: Torment EE.",
    sharePostSnapchat: "Poznaj polskie audio do Planescape: Torment EE — bezpłatny projekt fanowski.",
    sharePostFacebook: "Każdy głos ma swoją historię. Poznaj bezpłatny fanowski projekt polskiego audio do Planescape: Torment EE: 14 303 kwestie i próbki głosów.",
    sharePostX: "Planescape: Torment EE po polsku: 14 303 kwestie audio wygenerowane przez AI. Bezpłatny mod fanowski. Posłuchaj próbek.",
    sharePostWhatsApp: "Zobacz bezpłatny fanowski projekt polskiego audio do Planescape: Torment EE — 14 303 kwestie i próbki głosów.",
    sharePostTelegram: "Polskie audio do Planescape: Torment EE — 14 303 kwestie dialogowe. Bezpłatny mod fanowski z próbkami głosów.",
    sharePostReddit: "Stworzyłem bezpłatny fanowski mod z polskim audio do Planescape: Torment EE. Zawiera 14 303 wygenerowane kwestie dialogowe.",
    sharePostLinkedIn: "Projekt pełnego polskiego audio do Planescape: Torment EE — synteza AI i otwarty proces tworzenia.",
    shareCopied: "Link do projektu skopiowany.",
    shareCopyFailed: "Nie udało się skopiować linku. Skopiuj adres strony z paska przeglądarki.",
    sharePostCopyFailed: "Nie udało się skopiować tekstu posta. Otwarty serwis możesz uzupełnić ręcznie.",
    sharePrepared: "Tekst posta skopiowano, grafika promocyjna pobrana. Wklej tekst, dodaj obraz i opublikuj.",
    shareComposerPrepared: "Tekst skopiowano. Jeśli formularz go nie wstawi, wklej go przed publikacją i sprawdź podgląd grafiki.",
    visitPage: "Odwiedź stronę",
    linkComingSoon: "Link wkrótce",
    nexusActive: "Strona moda na Nexus Mods",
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
    navShare: "Share",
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
    heroSupport: "Support the project",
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
    localVideoKicker: "LOCAL FILE PREVIEW",
    localVideoBody: "YouTube requires an HTTP(S) page address. Open the online site to play the video embedded on the page.",
    localVideoSiteAction: "Open the online site",
    localVideoYoutubeAction: "Open on YouTube",
    youtubeTitle: "Polish audio for Planescape: Torment — video",
    audioKicker: "06 <span>·</span> VOICE SAMPLES",
    audioTitle: "Listen <em>first.</em>",
    audioSamplesLabel: "Polish audio samples",
    playSample: "Play",
    pauseSample: "Pause",
    seekSample: "Recording position",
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
    releaseBody: "Download the free fan-made mod 0.1.1 directly from GitHub Releases.",
    downloadButton: "Download mod from GitHub · 0.1.1",
    nexusButton: "Nexus Mods mod page",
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
    stageThreeTitle: "Mod release 0.1.1",
    stageThreeBody: "The full archive is published on GitHub Releases.",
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
    shareKicker: "PASS IT ON",
    shareBody: "An icon opens a share form or downloads the graphic and copies post text.",
    shareGroupLabel: "Share the project on a social network",
    shareInstagramLabel: "Download the graphic, copy the post text, and open Instagram",
    shareFacebookLabel: "Share the project on Facebook",
    shareTikTokLabel: "Download the graphic, copy the post text, and open TikTok",
    sharePinterestLabel: "Share via Pinterest",
    shareSnapchatLabel: "Share via Snapchat",
    shareWeChatLabel: "Download the graphic, copy the post text, and open WeChat",
    shareDouyinLabel: "Download the graphic, copy the post text, and open Douyin",
    shareBilibiliLabel: "Download the graphic, copy the post text, and open Bilibili",
    shareWeiboLabel: "Share via Weibo",
    shareXLabel: "Share via X",
    shareWhatsAppLabel: "Share via WhatsApp",
    shareTelegramLabel: "Share via Telegram",
    shareRedditLabel: "Share via Reddit",
    shareLinkedInLabel: "Share the project on LinkedIn",
    shareCopyLabel: "Copy project link",
    shareDataTitle: "Polish voices for Planescape: Torment",
    shareDataText: "Discover this fan-made Polish voice-over project for Planescape: Torment EE.",
    shareGraphicPath: "./assets/social-promo-en.jpg",
    shareGraphicUrl: "https://blodytrav3l3r.github.io/planescape-torment-polish-voices/assets/social-promo-en.jpg",
    shareGraphicFile: "planescape-torment-polish-voices-en.jpg",
    ogPromoImageAlt: "Promotional poster for the Polish Planescape: Torment EE voice-over, with the original game logo and Polish flag.",
    sharePostInstagram: "Every voice has a story. Hear 14,303 Polish lines for Planescape: Torment EE in this free fan-made project.",
    sharePostTikTok: "What would Sigil sound like in Polish? 14,303 lines in a fan-made Planescape: Torment EE mod. Listen to samples.",
    sharePostPinterest: "14,303 Polish dialogue lines for Planescape: Torment EE. A free fan-made mod with voice samples.",
    sharePostWeChat: "Discover a free fan-made Polish audio project for Planescape: Torment EE, featuring 14,303 dialogue lines.",
    sharePostDouyin: "Planescape: Torment EE in Polish — 14,303 lines created with AI voice synthesis. A fan-made project.",
    sharePostBilibili: "Planescape: Torment EE with Polish audio: 14,303 lines, voice samples, and a free fan-made mod.",
    sharePostWeibo: "Every voice has a story — 14,303 Polish lines for Planescape: Torment EE.",
    sharePostSnapchat: "Discover the Polish audio for Planescape: Torment EE — a free fan-made project.",
    sharePostFacebook: "Every voice has a story. Discover this free fan-made Polish audio project for Planescape: Torment EE: 14,303 lines and voice samples.",
    sharePostX: "Planescape: Torment EE in Polish: 14,303 AI-generated dialogue lines. Free fan-made mod. Listen to samples.",
    sharePostWhatsApp: "Take a look at this free fan-made Polish audio project for Planescape: Torment EE — 14,303 lines and voice samples.",
    sharePostTelegram: "Polish audio for Planescape: Torment EE — 14,303 dialogue lines. Free fan-made mod with voice samples.",
    sharePostReddit: "I made a free fan-made mod with Polish audio for Planescape: Torment EE. It includes 14,303 generated dialogue lines.",
    sharePostLinkedIn: "A complete Polish audio project for Planescape: Torment EE — AI voice synthesis and an open creative process.",
    shareCopied: "Project link copied.",
    shareCopyFailed: "Could not copy the link. Copy the page address from your browser.",
    sharePostCopyFailed: "Could not copy the post text. You can enter it manually in the open service.",
    sharePrepared: "The post text was copied and the promo graphic downloaded. Paste the text, attach the image, and publish.",
    shareComposerPrepared: "The post text was copied. If the form does not prefill it, paste it before publishing and check the graphic preview.",
    visitPage: "Visit page",
    linkComingSoon: "Coming soon",
    nexusActive: "Nexus Mods mod page",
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
  const resolvedVideoId = videoId ?? iframe?.dataset.videoId;
  const localNotice = document.querySelector("#youtubeLocalNotice");
  if (!/^[A-Za-z0-9_-]{11}$/.test(resolvedVideoId ?? "")) return;

  if (window.location.protocol === "file:") {
    if (iframe) {
      iframe.hidden = false;
      iframe.src = "https://blodytrav3l3r.github.io/planescape-torment-polish-voices/youtube-embed.html";
    }
    if (localNotice) localNotice.hidden = true;
    return;
  }

  if (localNotice) localNotice.hidden = true;
  if (iframe) {
    iframe.title = copy[currentLanguage].youtubeTitle;
    iframe.hidden = false;
    const parameters = new URLSearchParams({ rel: "0" });
    if (/^[A-Za-z0-9_-]{16}$/.test(iframe.dataset.shareCode ?? "")) parameters.set("si", iframe.dataset.shareCode);
    const source = `https://www.youtube.com/embed/${resolvedVideoId}?${parameters.toString()}`;
    if (iframe.src !== source) iframe.src = source;
    return;
  }

  const videoPlaceholder = document.querySelector("#youtubePlaceholder");
  if (!videoPlaceholder) return;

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
    player.src = `https://www.youtube.com/embed/${resolvedVideoId}?autoplay=1&rel=0`;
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

const initializeHeroAtmosphere = () => {
  const canvas = document.querySelector(".support-atmosphere");
  const hero = canvas?.closest(".hero");
  const context = canvas?.getContext("2d");
  if (!canvas || !hero || !context) return;

  const motionPreference = window.matchMedia("(prefers-reduced-motion: reduce)");
  let prefersReducedMotion = motionPreference.matches;
  const random = (minimum, maximum) => minimum + Math.random() * (maximum - minimum);
  let dimensions = { width: 0, height: 0, ratio: 1 };
  let wisps = [];
  let sparks = [];
  let frame = null;
  let previousTime = 0;
  let visible = true;

  const drawWisp = (wisp) => {
    const fadeIn = Math.min(wisp.age / 2.8, 1);
    const fadeOut = Math.min((wisp.lifetime - wisp.age) / 5.5, 1);
    const opacity = Math.max(0, fadeIn * fadeOut * wisp.alpha);
    const growth = .82 + Math.min(wisp.age / wisp.lifetime, 1) * .34;
    context.save();
    context.globalAlpha = opacity;
    context.translate(wisp.x, wisp.y);
    context.scale(wisp.radiusX * growth, wisp.radiusY * growth);
    const glow = context.createRadialGradient(0, 0, 0, 0, 0, 1);
    glow.addColorStop(0, `rgba(${wisp.color},0.12)`);
    glow.addColorStop(.34, `rgba(${wisp.color},0.065)`);
    glow.addColorStop(.72, `rgba(${wisp.color},0.018)`);
    glow.addColorStop(1, `rgba(${wisp.color},0)`);
    context.fillStyle = glow;
    context.fillRect(-1, -1, 2, 2);
    context.restore();
  };

  const drawSpark = (spark, timestamp) => {
    const twinkle = .36 + (Math.sin(timestamp * .003 + spark.phase) + 1) * .19;
    const glow = context.createRadialGradient(spark.x, spark.y, 0, spark.x, spark.y, spark.radius * 1.7);
    glow.addColorStop(0, `rgba(${spark.color},${twinkle})`);
    glow.addColorStop(.32, `rgba(${spark.color},${twinkle * .22})`);
    glow.addColorStop(1, `rgba(${spark.color},0)`);
    context.fillStyle = glow;
    context.fillRect(spark.x - spark.radius * 1.7, spark.y - spark.radius * 1.7, spark.radius * 3.4, spark.radius * 3.4);
  };

  const drawFrame = (timestamp, delta) => {
    const { width, height } = dimensions;
    context.clearRect(0, 0, width, height);
    context.globalCompositeOperation = "screen";
    wisps = wisps.map((wisp) => {
      const nextX = wisp.x + wisp.speed * delta;
      const age = wisp.age + delta;
      if (age >= wisp.lifetime || nextX > width + wisp.radiusX * 2) {
        const phase = random(0, Math.PI * 2);
        const baseY = random(height * .66, height * .9);
        const recycled = { ...wisp, x: -wisp.radiusX - random(0, width * .06), baseY, y: baseY + Math.sin(phase) * wisp.turbulence, age: 0, lifetime: random(15, 28), phase };
        drawWisp(recycled);
        return recycled;
      }
      const next = { ...wisp, x: nextX, y: wisp.baseY - wisp.rise * age + Math.sin(timestamp * .00042 + wisp.phase) * wisp.turbulence, age };
      drawWisp(next);
      return next;
    });
    sparks = sparks.map((spark) => {
      let x = spark.x + spark.speed * delta;
      let y = spark.y - spark.rise * delta + Math.sin(timestamp * .001 + spark.phase) * .2;
      if (x > width + 24 || y < height * .2) {
        x = x > width + 24 ? -12 : x;
        y = height * (.55 + (spark.phase % 1) * .25);
      }
      const next = { ...spark, x, y };
      drawSpark(next, timestamp);
      return next;
    });
    context.globalCompositeOperation = "source-over";
  };

  const resize = () => {
    const bounds = hero.getBoundingClientRect();
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    dimensions = { width: bounds.width, height: bounds.height, ratio };
    canvas.width = Math.max(1, Math.round(bounds.width * ratio));
    canvas.height = Math.max(1, Math.round(bounds.height * ratio));
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    wisps = Array.from({ length: 46 }, (_, index) => ({
      x: random(0, bounds.width),
      baseY: random(bounds.height * .66, bounds.height * .9),
      y: 0,
      age: random(0, 17),
      lifetime: random(15, 28),
      radiusX: random(Math.max(32, bounds.width * .035), Math.max(70, bounds.width * .09)),
      radiusY: random(Math.max(20, bounds.height * .035), Math.max(42, bounds.height * .075)),
      speed: random(34, 82),
      rise: random(4, 10),
      turbulence: random(7, 18),
      alpha: random(.16, .34),
      phase: index * 1.7,
      color: ["201,169,111", "128,107,159", "166,78,50", "92,111,101"][index % 4]
    }));
    wisps = wisps.map((wisp) => ({ ...wisp, y: wisp.baseY - wisp.rise * wisp.age + Math.sin(wisp.phase) * wisp.turbulence }));
    sparks = Array.from({ length: 20 }, (_, index) => ({
      x: random(0, bounds.width),
      y: random(bounds.height * .45, bounds.height * .86),
      speed: random(25, 70),
      rise: random(25, 58),
      radius: random(.5, .9),
      phase: index * .83,
      color: index % 4 === 0 ? "166,78,50" : "226,202,150"
    }));
    drawFrame(0, 0);
  };

  const animate = (timestamp) => {
    if (!visible || document.hidden) return;
    const delta = previousTime ? Math.min((timestamp - previousTime) / 1000, .05) : 0;
    previousTime = timestamp;
    drawFrame(timestamp, delta);
    frame = window.requestAnimationFrame(animate);
  };

  const start = () => {
    if (prefersReducedMotion || frame !== null || !visible || document.hidden) return;
    previousTime = 0;
    frame = window.requestAnimationFrame(animate);
  };

  const stop = () => {
    if (frame !== null) window.cancelAnimationFrame(frame);
    frame = null;
    previousTime = 0;
  };

  motionPreference.addEventListener("change", (event) => {
    prefersReducedMotion = event.matches;
    if (prefersReducedMotion) {
      stop();
      drawFrame(0, 0);
      return;
    }
    start();
  });

  resize();
  if ("ResizeObserver" in window) new ResizeObserver(resize).observe(hero);
  else window.addEventListener("resize", resize, { passive: true });
  document.addEventListener("visibilitychange", () => document.hidden ? stop() : start());
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible) start();
      else stop();
    }).observe(hero);
  } else {
    start();
  }
  if (!prefersReducedMotion) start();
};

const formatAudioTime = (seconds) => {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const wholeSeconds = Math.floor(seconds);
  return `${Math.floor(wholeSeconds / 60)}:${String(wholeSeconds % 60).padStart(2, "0")}`;
};

const drawAudioWaveform = (canvas, peaks, progress) => {
  const context = canvas.getContext("2d");
  if (!context) return;

  const width = 960;
  const height = 44;
  const center = height / 2;
  const slot = width / peaks.length;
  canvas.width = width;
  canvas.height = height;
  context.clearRect(0, 0, width, height);

  peaks.forEach((peak, index) => {
    const barHeight = Math.max(2, peak * 38);
    const x = index * slot + slot * 0.25;
    context.fillStyle = index / peaks.length <= progress ? "#e2ca96" : "rgba(201, 169, 111, .36)";
    context.fillRect(x, center - barHeight / 2, Math.max(1, slot * 0.5), barHeight);
  });
};

const updateWaveformPlayer = (player, audio, card, peaks) => {
  const button = player.querySelector(".waveform-play");
  const track = player.querySelector(".waveform-track");
  const canvas = player.querySelector("canvas");
  const currentTime = player.querySelector("[data-current-time]");
  const durationTime = player.querySelector("[data-duration-time]");
  const duration = Number.isFinite(audio.duration) ? audio.duration : 0;
  const progress = duration > 0 ? audio.currentTime / duration : 0;
  const title = card.querySelector("h3")?.textContent.trim() ?? "";
  const playing = !audio.paused && !audio.ended;

  if (button) {
    button.textContent = playing ? "Ⅱ" : "▶";
    button.setAttribute("aria-label", `${playing ? copy[currentLanguage].pauseSample : copy[currentLanguage].playSample}: ${title}`);
  }
  if (track) {
    track.setAttribute("aria-label", copy[currentLanguage].seekSample);
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", String(duration));
    track.setAttribute("aria-valuenow", String(audio.currentTime || 0));
    track.setAttribute("aria-valuetext", `${formatAudioTime(audio.currentTime)} / ${formatAudioTime(duration)}`);
  }
  if (currentTime) currentTime.textContent = formatAudioTime(audio.currentTime);
  if (durationTime) durationTime.textContent = formatAudioTime(duration);
  if (canvas) drawAudioWaveform(canvas, peaks, progress);
};

const initializeWaveformPlayers = () => {
  document.querySelectorAll("[data-audio-sample]").forEach((card) => {
    const audio = card.querySelector("[data-audio-player]");
    const host = card.querySelector(".sample-player");
    const filename = decodeURIComponent((audio?.src ?? "").split("?")[0].split("/").pop() ?? "");
    const peaks = waveformPeaks[filename];
    if (!audio || !host || !Array.isArray(peaks) || peaks.length === 0) return;

    const player = document.createElement("div");
    player.className = "waveform-player";
    const button = document.createElement("button");
    button.className = "waveform-play";
    button.type = "button";
    button.setAttribute("aria-label", copy[currentLanguage].playSample);
    const track = document.createElement("div");
    track.className = "waveform-track";
    track.setAttribute("role", "slider");
    track.setAttribute("aria-label", copy[currentLanguage].seekSample);
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", "0");
    track.setAttribute("aria-valuenow", "0");
    track.setAttribute("aria-valuetext", "0:00 / 0:00");
    track.tabIndex = 0;
    const canvas = document.createElement("canvas");
    canvas.setAttribute("aria-hidden", "true");
    track.append(canvas);
    const timeGroup = document.createElement("span");
    timeGroup.className = "waveform-time";
    const currentTime = document.createElement("span");
    currentTime.className = "waveform-current";
    currentTime.dataset.currentTime = "true";
    currentTime.textContent = "0:00";
    const separator = document.createElement("span");
    separator.className = "waveform-time-separator";
    separator.setAttribute("aria-hidden", "true");
    separator.textContent = "/";
    const durationTime = document.createElement("span");
    durationTime.className = "waveform-duration";
    durationTime.dataset.durationTime = "true";
    durationTime.textContent = "0:00";
    timeGroup.append(currentTime, separator, durationTime);
    player.append(button, track, timeGroup);
    host.append(player);

    audio.controls = false;
    audio.classList.add("waveform-audio");
    audio.setAttribute("aria-hidden", "true");
    audio.tabIndex = -1;

    const update = () => updateWaveformPlayer(player, audio, card, peaks);
    const seek = (clientX) => {
      if (!Number.isFinite(audio.duration) || audio.duration <= 0) return;
      const bounds = track.getBoundingClientRect();
      if (bounds.width <= 0) return;
      const fraction = Math.max(0, Math.min(1, (clientX - bounds.left) / bounds.width));
      audio.currentTime = fraction * audio.duration;
      update();
    };

    button.addEventListener("click", () => {
      if (!audio.paused) {
        audio.pause();
        return;
      }
      document.querySelectorAll("[data-audio-player]").forEach((otherAudio) => {
        if (otherAudio !== audio) otherAudio.pause();
      });
      audio.play().catch(update);
    });
    track.addEventListener("pointerdown", (event) => {
      track.setPointerCapture(event.pointerId);
      seek(event.clientX);
    });
    track.addEventListener("pointermove", (event) => {
      if (event.buttons === 1) seek(event.clientX);
    });
    track.addEventListener("keydown", (event) => {
      const step = event.shiftKey ? 10 : 5;
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        audio.currentTime = Math.max(0, Math.min(audio.duration || 0, audio.currentTime + (event.key === "ArrowRight" ? step : -step)));
        update();
      } else if (event.key === "Home" || event.key === "End") {
        event.preventDefault();
        audio.currentTime = event.key === "Home" ? 0 : audio.duration || 0;
        update();
      }
    });
    ["durationchange", "loadedmetadata", "timeupdate", "play", "pause", "ended"].forEach((eventName) => audio.addEventListener(eventName, update));
    update();
  });
};

const refreshWaveformPlayers = () => {
  document.querySelectorAll(".waveform-player").forEach((player) => {
    const card = player.closest("[data-audio-sample]");
    const audio = card?.querySelector("[data-audio-player]");
    const filename = decodeURIComponent((audio?.src ?? "").split("?")[0].split("/").pop() ?? "");
    const peaks = waveformPeaks[filename];
    if (card && audio && Array.isArray(peaks)) updateWaveformPlayer(player, audio, card, peaks);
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

const projectShareUrl = "https://blodytrav3l3r.github.io/planescape-torment-polish-voices/";

const updateShareLinks = (strings) => {
  const encodedUrl = encodeURIComponent(projectShareUrl);
  const encodedPost = (key) => encodeURIComponent(strings[key] ?? strings.shareDataText);
  const shareUrls = {
    x: `https://x.com/intent/tweet?text=${encodedPost("sharePostX")}&url=${encodedUrl}`,
    whatsapp: `https://wa.me/?text=${encodeURIComponent(`${strings.sharePostWhatsApp} ${projectShareUrl}`)}`,
    telegram: `https://t.me/share/url?url=${encodedUrl}&text=${encodedPost("sharePostTelegram")}`,
    reddit: `https://www.reddit.com/submit?url=${encodedUrl}&title=${encodedPost("sharePostReddit")}`,
    facebook: `https://www.facebook.com/sharer/sharer.php?u=${encodedUrl}`,
    linkedin: `https://www.linkedin.com/sharing/share-offsite/?url=${encodedUrl}`,
    pinterest: `https://www.pinterest.com/pin/create/button/?url=${encodedUrl}&media=${encodeURIComponent(strings.shareGraphicUrl)}&description=${encodedPost("sharePostPinterest")}`,
    snapchat: `https://www.snapchat.com/share?link=${encodedUrl}`,
    weibo: `https://service.weibo.com/share/share.php?url=${encodedUrl}&title=${encodedPost("sharePostWeibo")}`
  };

  document.querySelectorAll("[data-share-platform]").forEach((link) => {
    const url = shareUrls[link.dataset.sharePlatform];
    if (url) link.href = url;
  });
};

const copyTextToClipboard = async (value) => {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value);
      return true;
    }
  } catch {
    // Try the legacy copy command for browsers that deny the Clipboard API.
  }

  const field = document.createElement("textarea");
  field.value = value;
  field.setAttribute("readonly", "");
  field.style.position = "fixed";
  field.style.opacity = "0";
  document.body.append(field);
  field.select();
  try {
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    field.remove();
  }
};

const showShareStatus = (message) => {
  const status = document.querySelector("#shareStatus");
  if (status) status.textContent = message;
};

const downloadShareGraphic = (strings) => {
  const link = document.createElement("a");
  link.href = strings.shareGraphicPath;
  link.download = strings.shareGraphicFile;
  document.body.append(link);
  link.click();
  link.remove();
};

document.querySelector("#copyShareLink")?.addEventListener("click", async () => {
  const copied = await copyTextToClipboard(projectShareUrl);
  showShareStatus(copied ? copy[currentLanguage].shareCopied : copy[currentLanguage].shareCopyFailed);
});

document.querySelectorAll("[data-share-native]").forEach((button) => {
  button.addEventListener("click", async () => {
    const strings = copy[currentLanguage];
    const post = strings[button.dataset.shareMessage] ?? strings.shareDataText;
    const destinations = {
      instagram: "https://www.instagram.com/",
      tiktok: "https://www.tiktok.com/upload/",
      wechat: "https://www.wechat.com/",
      douyin: "https://creator.douyin.com/creator-micro/content/upload",
      bilibili: "https://member.bilibili.com/platform/upload/video/frame"
    };
    const destination = destinations[button.dataset.sharePortal];
    if (destination) window.open(destination, "_blank", "noopener,noreferrer");
    downloadShareGraphic(strings);
    const copied = await copyTextToClipboard(`${post} ${projectShareUrl}`);
    showShareStatus(copied ? copy[currentLanguage].sharePrepared : copy[currentLanguage].sharePostCopyFailed);
  });
});

document.querySelectorAll("[data-share-platform][data-share-message]").forEach((link) => {
  link.addEventListener("click", async () => {
    const strings = copy[currentLanguage];
    const post = strings[link.dataset.shareMessage] ?? strings.shareDataText;
    const copied = await copyTextToClipboard(`${post} ${projectShareUrl}`);
    showShareStatus(copied ? copy[currentLanguage].shareComposerPrepared : copy[currentLanguage].sharePostCopyFailed);
  });
});

const setLanguage = (language) => {
  const selectedLanguage = copy[language] ? language : "pl";
  const strings = copy[selectedLanguage];
  currentLanguage = selectedLanguage;
  updateShareLinks(strings);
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
  refreshWaveformPlayers();

  document.querySelectorAll("[data-i18n-aria-label]").forEach((element) => {
    const translated = strings[element.dataset.i18nAriaLabel];
    if (typeof translated === "string") element.setAttribute("aria-label", translated);
  });

  document.querySelectorAll("[data-i18n-title]").forEach((element) => {
    const translated = strings[element.dataset.i18nTitle];
    if (typeof translated === "string") element.title = translated;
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
initializeHeroAtmosphere();
initializeWaveformPlayers();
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
