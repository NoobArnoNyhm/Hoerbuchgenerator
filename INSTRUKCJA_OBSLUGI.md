# Instrukcja obsługi

Ta instrukcja jest w `Polski` i jest dla osób, które używają Hoerbuchgenerator. Opisuje tylko obsługę: co trzeba
wpisać, co aplikacja robi, jakie komunikaty się pojawiają i co robić, gdy coś nie wychodzi.

Instrukcje innych języków: [BEDIENUNGSANLEITUNG.md](BEDIENUNGSANLEITUNG.md) (Deutsch),
[USERMANUAL.md](USERMANUAL.md) (English), [MODE_EMPLOI.md](MODE_EMPLOI.md) (Français).

## 1. Co aplikacja robi

Aplikacja pracuje z własnym głosem. Składa się z trzech obszarów:

1. **Klonowanie głosu** - z nagrania referencyjnego powstaje profil głosu.
2. **Synteza mowy** - z tekstu, plików TXT, PDF i EPUB powstaje audiobook.
3. **Audio na tekst** - plik audio jest transkrybowany i przekazany jako tekst.

Wszystkie trzy obszary używają tego samego miejsca na zadanie. Jedno zadanie pracuje na raz.
Zadania wykonują się w tle; interfejs pokazuje stan cały czas.

## 2. Przygotowanie i start

Warunki:

- Modele są raz inicializowane (wagi modeli leżą w folderze modeli pod `data/`).
- FFmpeg i FFprobe są zainstalowane i osiągalne w ścieżce wyszukiwania. Bez nich żaden plik audio
  nie może być odczytany.
- Aplikacja działa. W trybie Docker kontener jest uruchamiany przez `initialize.sh` albo
  `initialize.ps1`.

Potem interfejs jest osiągalny w przeglądarce pod `http://127.0.0.1:8000/ui`. Aplikacja liczy
lokalnie; do jednorazowego pobrania modeli potrzebne jest połączenie z Hugging Face, w zwykłej
pracy nie.

Przy otwarciu stoi u góry: **Modele i stan zadań są wczytywane ...**. Dopiero gdy tam stoi
**Gotowe**, zadania mogą się zacząć. Dopóki modeli brakuje, aplikacja jest użyteczna, ale zadania
są odrzucane.

## 3. Interfejs w skrócie

- **U góry:** stan zadania i przyciski **Przerwij zadanie**.
- **Pośrodku:** cztery karty: Głosy, Klonowanie głosu, Synteza mowy, Audio na tekst. Na karcie
  Synteza mowy stoi też zbiór audiobooków z odtwarzaniem, pobieraniem i usuwaniem.
- **Na dole:** ustawienia Gradio z wyborem języka.

Stan jest odnawiany co dwie sekundy. Nowe audiobooki pojawiają się, gdy zadanie jeszcze pracuje.

## 4. Tworzenie głosu

1. Otworzyć kartę `Synteza głosu`.
2. Wpisać `Nazwa głosu`, na przykład `Mój głos`. Nazwa jest zmieniana na nazwę porządkową; może
  mieć najwyżej 120 znaków.
3. Wybrać plik pod `Nagranie referencyjne (WAV lub MP3)`.
4. Przeczytać uwagę o zgodzie.
5. Kliknąć `Utwórz głos`.

Co aplikacja robi:

- Plik jest zabezpieczany i sprowadzany do tej samej głośności.
- Fragment około 30 sekund jest wybierany (możliwe między 20 a 40 sekundami).
- Fragment jest transkrybowany i język jest rozpoznawany.
- Z nazwy, transkryptu, promptu i audio przykładowego powstaje profil głosu.
- Profil pojawia się dopiero, gdy wszystkie części się udały. Dotąd nie jest widoczny.

Dobre nagranie referencyjne:

- mówi jedna osoba, bez muzyki, bez szumu, bez pogłosu
- wyraźnie wymówione zdania, co najmniej pół minuty
- na początku i na końcu krótka pauza co najmniej 0,2 sekundy
- WAV jest lepszy niż MP3; plik może mieć najwyżej 100 MB i najwyżej 4 godziny

Fragment jest ustawiany na granicach słów. Gdy granica słowa leży poza udowodnionej pauzy, jest
wciągnięta do pauzy. Gdy nie ma dopuszczalnej granicy, okno zastępcze jest wzięty z granic słów.
Stoi to jako nota w folderze roboczym.

Potem `Istniejące głosy` pokazuje profil; `Audio przykładowe` jest odtwarzane.

## 5. Tworzenie audiobooka

1. Otworzyć kartę `Synteza mowy`.
2. Wybrać `Głos`.
3. Wpisać tekst **albo** wybrać pliki TXT, PDF i EPUB (najwyżej 20 plików).
4. Podać `Nazwa wyjściowa (przy bezpośrednim tekście)`, gdy tekst był wpisany bezpośrednio.
5. Wybrać `Język`: `Automatyczny z głosu` albo kod języka jak `de`, `en`, `es`, `fr`, `it`, `ja`,
  `ko`, `pt`, `ru`, `zh`.
6. Wybrać `Format wyjściowy`: `mp3` albo `wav`.
7. Kliknąć `Syntetyzuj tekst`.

Opcjonalnie można ustawić `Temperatura (opcjonalnie)` i
`Wartość top-p (opcjonalnie)`. Temperatura musi być skończoną liczbą większą od 0, a top-p
musi mieścić się w zakresie od 0 do 1 włącznie. Należy użyć kropki dziesiętnej,
na przykład 0.8. Puste pola oznaczają ustawienia modelu. Wartości wpływają na
losowość, ale nie gwarantują stałego głosu.

`Minimalny rozmiar fragmentu (znaki)` i `Maksymalny rozmiar fragmentu (znaki)`
mają początkowo wartości 400 i 600. Obie muszą być dodatnimi liczbami
całkowitymi, a minimum musi być mniejsze od maksimum. Maksimum jest wartością
docelową: długie zdanie może ją przekroczyć, zużyć więcej pamięci i czasu lub
osiągnąć ograniczenia modelu. Bardzo długie fragmenty mogą dać niepełne
nagranie; jego kompletność nie jest sprawdzana automatycznie.

Co aplikacja robi:

- W każdym akapicie tekst jest dzielony przy ostatnim wykrytym końcu zdania
  w wybranym zakresie albo przy pierwszym za nim. Koniec akapitu może dać
  krótszy fragment.
  Przy podziale zdań uwzględniane są typowe skróty i daty, ale nie każda
  forma może zostać rozpoznana automatycznie.
- Między odcinkami jest stawiana krótka pauza (0,3 sekundy), między akapitami 0,7 sekundy.
- Głośność jest sprowadzana do -20 LUFS, szczytowa wartość do -2 dBTP.
- Wynik jest odkładany dopiero po sprawdzeniu. Niekompletny plik nie jest pokazany.

Pliki czytelne:

- **TXT** jest czytany jako UTF-8; BOM na początku jest pomijany.
- **PDF** jest czytany tylko z istniejącej warstwy tekstu. Skanowany PDF bez warstwy tekstu nie
  jest rozpoznany. Powtarzające się nagłówki i stopki, numery stron i rzymskie numery stron są
  pomijane.
- **EPUB** jest czytany w kolejności czytania. Nawigacja, nagłówki i stopki, spis treści i ukryte
  treści są pomijane. Odwołanie z archiwum na zewnątrz jest odrzucone.
- Przy kilku plikach każdy plik jest nazwany osobno. Takie same nazwy wyjściowe prowadzą do
  komunikatu.

Stan zadania pokazuje postęp i pozostały czas. Gdy pozostały czas nie jest jeszcze znany, stoi
`(pozostały czas nastąpi)`.

## 6. Zbiór audiobooków

Pod `Utworzone audiobooki` stoją wszystkie pliki WAV i MP3 w folderze wyjściowym, także pliki
dodane ręką. Wielkie litery, spacje i znaki diakrytyczne są dozwolone. Podfoldery, ukryte pliki
pośrednie i linki nie są pokazane.

Najnowszy plik stoi u góry. Kolejność jest przechowywana w pliku katalogu
(`data/config/output-catalog.json`) i pozostaje taka po restartach. Nieczytelny plik katalogu jest
zgłaszany jako błąd i nie jest zamieniany cicho.

Każdy wiersz ma:

- odtwarzacz, który czyta plik dopiero w razie potrzeby,
- `Pobierz`,
- `Usuń`.

`Usuń` jest nieodwołalne. Obowiązkowe zapytanie wymienia dokładnie jeden plik: `Plik ` potem nazwa,
potem ` jest nieodwołalnie usuwany z wyjścia. Tego nie można cofnąć.` `Anuluj` zamyka zapytanie bez
usunięcia. Nie ma wyboru wielu i nie ma zbiorowego usuwania. Plik, który został między czasem
wymieniony, musi być wybrany i potwierdzony ponownie. Pobierania nie można cofnąć.

## 7. Audio na tekst

1. Otworzyć kartę `Audio na tekst`.
2. Wybrać plik WAV albo MP3.
3. Kliknąć `Transkrybuj`.

Plik jest transkrybowany całkowicie. Po zakończeniu pojawiają się tekst i rozpoznany język w
`Rozpoznany tekst`. Tekst nie jest przechowywany jako plik. Bez tekstu aplikacja daje komunikat.

Transkrypcja dzieli miejsce na zadanie z innymi zadaniami.

## 8. Stan zadania i przerwanie

Możliwe stany:

| Stan | Znaczenie |
|---|---|
| ****Gotowe** · Modele: ** | oba modele są wczytane |
| ****Modele są wczytywane** · Modele: ** | modele są przygotowywane |
| Głos jest przygotowywany ... / Transkrypcja jest przygotowywana ... | zadanie jest przyjęte |
| Klonowanie głosu w toku · Kroki:  | zadanie pracuje |
| Synteza mowy · Cząstki / pozostały czas:  | odcinek jest mówiony |
| Przerwanie żądane; worker zostanie zatrzymany i wczytany ponownie. | przerwanie działa, modele są wczytywane ponownie |
| Głos utworzony:  / Synteza mowy zakończona. / Rozpoznany tekst | zadanie jest gotowe |
| **Klonowanie głosu przerwane.** | zadanie zostało zakończone |
| Synteza mowy nie powiodła się:  | zadanie jest zakończone z komunikatem |

`Przerwij zadanie` jest aktywne tylko, gdy zadanie pracuje. Przerwanie kończy proces modeli
natychmiast. Modele są potem wczytywane ponownie; przez ten czas miejsce na zadanie pozostaje
zajęte. Nieukończone pliki przerwanego zadania są usuwane. Gotowy profil głosu zostaje zachowany.

## 9. Język interfejsu

Interfejs uruchamia się po niemiecku. Język wybiera się w ustawieniach Gradio na dole,
bez dodatkowego menu. `Deutsch`, `English`, `Français` i `Polski` mają tłumaczenia.
Wybór zostaje w przeglądarce po przeładowaniu. Zmieniają się wszystkie teksty aplikacji,
w tym stan zadań i biblioteka książek audio. To **nie** zmienia języka syntezy mowy
i **nie** zmienia języka transkrypcji.

## 10. Limity

| Co | Limit |
|---|---|
| Plik audio (referencja i transkrypcja) | 100 MB, najwyżej 4 godziny |
| Format | WAV i MP3 |
| Pliki wejściowe dla syntezy | TXT, PDF, EPUB, najwyżej 20 plików |
| Ilość tekstu | 10 MB |
| Fragment dla głosu | 20 do 40 sekund, cel 30 sekund |
| Zadania na raz | jedno |
| Odnowienie stanu | co 2 sekundy |

## 11. Komunikaty i ich znaczenie

| Komunikat | Przyczyna | Co robić |
|---|---|---|
| **Inne zadanie już działa.** | jedno zadanie na raz | zakończyć pracujące zadanie albo czekać |
| **Serwis głosu nie jest jeszcze gotowy.** | modele brakuje albo nie są wczytane | sprawdzić inicjalizację, restartować |
| **Plik audio przekracza limit wgrywania.** | ponad 100 MB | wziąć mniejszy plik |
| **Plik audio jest pusty.** | pusty plik | sprawdzić plik |
| **Dozwolone są tylko pliki WAV i MP3.** | zły format | wybrać WAV albo MP3 |
| **Wybrany głos nie został znaleziony.** | profil brakuje albo nazwa się zmieniła | wybrać głos ponownie |
| **Z dokumentu nie udało się wyodrębnić tekstu.** | skanowany PDF, pusty plik, nieczytelny EPUB | sprawdzić warstwę tekstu, wziąć inny plik |
| **Kilka plików ma tę samą nazwę wyjściową.** | takie same nazwy | zmienić nazwy |
| **Plik wyjściowy o tej nazwie już istnieje.** | nazwa zajęta | wybrać inną nazwę albo usunąć plik |
| **Katalog audiobooków jest nieprawidłowy lub nieczytelny.** | plik katalogu uszkodzony | zabezpieczyć katalog i go odtworzyć |
| **Audiobook został zmieniony. Proszę wybrać ponownie.** | plik został wymieniony poza aplikacją | odnowić stan, wybrać plik ponownie |
| **Transkrypcja Whisper nie jest dostępna.** | Whisper nie jest wczytany | sprawdzić modele |

## 12. Foldery i kopie

Pod `data/` leżą:

- `data/voices/` - profile głosów z transkryptem, promptem i audio przykładowym,
- `data/output/` - gotowe audiobooki,
- `data/config/` - plik katalogu; język interfejsu zostaje w przeglądarce,
- `data/models/` - foldery modeli,
- `data/work/` - folder roboczy; przy starcie opuszczone foldery robocze są usuwane.

Zabezpieczać: `data/voices`, `data/output` i `data/config` razem. Katalog należy do wyników; bez
katalogu kolejność nie jest zabezpieczona. Kopie są sprawą operatora.

## 13. Częste sytuacje

- **U góry nie stoi Gotowe.** Modele brakuje albo nie są kompletne. Powtórzyć inicjalizację;
  aplikacja nie wgrywa modeli podczas pracy.
- **Zadanie się nie zaczyna.** Inne zadanie jeszcze pracuje.
- **Przerwanie trwa.** Proces modeli jest kończony i oba modele są wczytywane ponownie.
- **Audio nie gra.** Pobieranie i usuwanie pozostają możliwe; sprawdzić FFmpeg albo format
  przeglądarki.
- **Audiobook nie jest pokazany.** Plik leży w podfolderze, jest ukryty albo jest linkiem. Te nie
  są pokazane.
- **Dwa okna przeglądarki pokazują różne stany.** Stan jest odnawiany co dwie sekundy; drugie okno
  pokazuje go przy następnym porównaniu.
- **Dłuższe książki potrzebują czasu.** Odcinki są mówione jeden po drugim. Stan pokazuje cząstki i
  pozostały czas.

## 14. Krótkie zestawienie

1. Uruchomić aplikację, czekać na **Gotowe** u góry.
2. Tworzyć głos: nazwa, nagranie referencyjne (wyraźna mowa, około 30 sekund, pauza na brzegu),
  `Utwórz głos`.
3. Audiobook: wybrać głos, tekst albo TXT/PDF/EPUB, nazwa wyjściowa, `Język`, format,
  `Syntetyzuj tekst`.
4. W zbiorze audiobooków: słuchać, pobierać albo usuwać. `Usuń` jest nieodwołalne.
5. Transkrypcja: wybrać plik audio, `Transkrybuj`.
6. Gdy coś nie wychodzi: przeczytać komunikat, zakończyć zadanie, sprawdzić limity.
