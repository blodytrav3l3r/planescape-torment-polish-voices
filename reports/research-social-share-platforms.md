# Udostępnianie z witryny — przegląd dokumentacji platform

Sprawdzone: 2026-12-10. Zakres: możliwości zwykłej statycznej strony, bez serwerowego OAuth ani aplikacji zarejestrowanej na platformach.

## Wnioski

- Statyczna strona może otworzyć udokumentowany formularz udostępniania i przekazać mu URL oraz tekst tylko tam, gdzie platforma przewiduje takie parametry. Użytkownik nadal wybiera odbiorców i zatwierdza publikację.
- **Telegram** obsługuje `https://t.me/share/url?url=…&text=…`; tekst jest edytowalny przed wysłaniem. **WhatsApp** obsługuje `https://wa.me/?text=…` i pokazuje listę kontaktów. **Snapchat** obsługuje `https://www.snapchat.com/share?link=…` i pozwala wybrać odbiorców. [Telegram](https://core.telegram.org/widgets/share), [WhatsApp](https://faq.whatsapp.com/5913398998672934/), [Snapchat](https://www.developers.snap.com/api/snapchat-for-web/social-plugins/share-link-to-snapchat)
- **Pinterest** ma formularz tworzenia pina z URL, obrazem i opisem; można przygotować pola `url`, `media`, `description`. [Pinterest](https://developers.pinterest.com/docs/web-features/buttons/)
- **X** ma oficjalne przyciski udostępniania, a generator X publikuje przycisk „Share”. Wariant intent może otworzyć edytor, ale X kontroluje zachowanie i może zmieniać je niezależnie od strony. [X Publish](https://publish.x.com/)
- **Facebook** pobiera przede wszystkim adres strony i jej Open Graph (`og:url`, `og:title`, `og:description`, `og:image`) do podglądu. Jego publiczna dokumentacja nie daje stronie statycznej ogólnego parametru do wpisania dowolnego tekstu jako gotowego podpisu. [Meta Sharing for Webmasters](https://developers.facebook.com/docs/sharing/webmasters)
- **LinkedIn** Share Plugin przekazuje URL do udostępnienia. Nie należy obiecywać automatycznego wstawienia własnego komentarza. [LinkedIn Share Plugin](https://learn.microsoft.com/en-gb/linkedin/consumer/integrations/self-serve/plugins/share-plugin)
- Dla **Instagramu** publiczny webowy przycisk prefill posta nie jest udokumentowany. Publikowanie przez API to osobny przepływ z autoryzacją i uprawnieniami dla kont profesjonalnych; changelog Meta pokazuje m.in. uprawnienie `instagram_business_content_publishing`. Zwykła strona może skopiować gotowy tekst i otworzyć Instagram, ale nie może dołączyć go do posta użytkownika. [Meta Instagram API changelog](https://developers.facebook.com/docs/instagram/platform/instagram-api/changelog/)
- **TikTok** rozróżnia mobilny Share Kit i Content Posting API. Publikowanie z aplikacji wymaga autoryzacji użytkownika (Login Kit i odpowiedni scope); strona statyczna bez integracji API nie może dodać posta ani prefillować edytora. [TikTok Share Kit](https://developers.tiktok.com/products/share-kit/), [Content Posting API](https://developers.tiktok.com/docs/en/content-posting-api-overview)
- **Douyin** analogicznie opisuje udostępnianie przez SDK oraz publikowanie przez API z autoryzacją użytkownika; nie jest to uniwersalny URL share-composer dla dowolnej strony. [Douyin Publish Solution](https://open.douyin.com/platform/resource/docs/ability/content-management/douyin-publish-solution), [Douyin Share SDK](https://open.douyin.com/platform/resource/docs/develop/share/ios-share-with-douyin)
- W dostępnej dokumentacji **WeChat** i **Bilibili** nie potwierdzono uniwersalnego webowego URL-a z parametrami dla tekstu i publikacji posta. Bez zweryfikowanego share endpointu bezpieczny przepływ to skopiowanie tekstu/linku i otwarcie oficjalnego serwisu.

## Zalecany przepływ dla projektu

1. Linki do udokumentowanych formularzy ustawiają od razu tekst/URL/obraz, gdy to wspierane.
2. Ikony platform bez publicznego web-composera kopiują krótki przygotowany post wraz z linkiem i otwierają oficjalny serwis (albo stronę publikacji, jeśli jest stabilna). Komunikat na stronie wyjaśnia, że trzeba wkleić i samodzielnie opublikować.
3. Nie próbujemy automatycznie publikować ani używać danych logowania. Zapis posta na koncie wymaga autoryzacji, aplikacji i zgód API danej platformy.
