# Kto wypowiada polską kwestię w Planescape: Torment EE?

W pliku `lang/pl_PL/dialog.tlk` numer wpisu (`StrRef`) wskazuje polski tekst. Wpis może też zawierać identyfikator nagrania (`ResRef`). Żadne z tych pól nie określa postaci. [Format TLK](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm)

Żeby ustalić mówiącego na podstawie plików gry, znajdź `StrRef` w stanach dialogu DLG. Odpowiedzi gracza są zapisane osobno w przejściach. Następnie sprawdź, które postacie wskazują ten dialog w plikach CRE i ARE. Dla członków drużyny pomocna jest też tabela `pdialog.2da`. Jeśli kilka postaci korzysta z tego samego dialogu, zachowaj wszystkie możliwe przypisania. [Opis formatów i przykłady z gry](research-pst-polish-speaker-attribution.md)

W projekcie [generator manifestu](../scripts/build_dialogue_manifest.py#L289-L334) pobiera polski tekst według `StrRef`, a w `game_dialog_resources` zapisuje listę dialogów z daną kwestią. Identyfikator postaci `speaker_id` pochodzi z nazwy pliku `*_voices.tra` angielskiego moda. Pole `original_audio` wskazuje plik WAV tego moda, więc samo jego wypełnienie nie potwierdza istnienia polskiego nagrania w grze.

W lokalnej instalacji 797 wpisów z flagą dźwięku w polskim TLK ma identyfikator obecny w indeksie chitin.key dla archiwum lang/pl_PL/data/voice.bif (1696 zasobów). Przykładowo wpisy 15053 i 33975 wskazują DAK206. Liczba wpisów nie określa liczby unikalnych nagrań ani postaci. Instalacja może zawierać zmiany z modów.
