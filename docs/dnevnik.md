# Dnevnik rada

Agentski LMS (SOTIS, Projekat 10) i njegov semantički sloj (Projekat 4).

## Nedelja 4 (26. 10. – 1. 11.)

Uradila sam pregled literature o agentima u LMS-u, MCP protokolu, agentnom upravljanju poslovnim procesima, process mining-u i evaluaciji agenata, i odredila gde se moje rešenje uklapa u postojeće radove. Profesoru sam poslala predlog pristupa i pitanja o modelu procesa, arhitekturi agenta i evaluaciji.

## Nedelja 5 (2. 11. – 8. 11.)

Na osnovu povratne informacije profesora definisala sam model procesa kao životni ciklus studenta na kursu: aktivnosti, preduslove, stanje izvedeno iz event loga i pravilo preporuke. Napravila sam backend (FastAPI) sa osam formi, bazom, event logom i preporukom sledeće akcije, uz test celog toka. Postavila sam GitHub repozitorijum.

## Nedelja 6 (9. 11. – 15. 11.)

Model procesa sam prebacila u deklarativni YAML fajl, iz kog backend čita preduslove i redosled preporuka, a agent će ga dobijati preko `GET /api/process`. Dodala sam proveru modela pri pokretanju i nove testove, a usput ispravila grešku zbog koje je nastavnik mogao da oceni zadatak sa drugog kursa. Dogovorila sam povezivanje projekta sa predmetom o semantičkom vebu.

## Nedelja 7 (16. 11. – 22. 11.)

Spojila sam granu sa deklarativnim modelom procesa u glavnu granu. Asistentu sam poslala predlog semantičkog sloja (ontologija procesa i događaja, standardi xAPI, Caliper i PROV-O, graf znanja dostupan agentu) i pitanja o obimu. Uvela sam ovaj dnevnik.

## Nedelja 8 (23.11. - 30.11.)

Napravila sam generator labeliranih scenarija za evaluaciju (15 šablona, 60 scenarija u dev i 60 u test skupu, sa različitim formulacijama tekstova) i alat koji meri tačnost preporuka. Referentno pravilo je tačno u svim strukturnim scenarijima, a netačno u svim scenarijima gde odgovor zavisi od sadržaja teksta ili blizine roka, što je prostor koji LLM agent treba da pokrije.
## Nedelja 9 (30.11. - 6.12.)

Spojila sam granu sa generatorom scenarija u glavnu granu i ispravila prikaz prijave na stranici za isprobavanje API-ja. Pripremila sam se i na vežbama predstavila dosadašnji rad i plan.

## Nedelja 10 (7.12. - 13.12.)

Sa profesorom sam dogovorila širi poslovni proces (uključujući ispite), opštije preporuke i automatizator preporučene akcije na frontu. Razloge preporuka i poruke o greškama zamenila sam šifrarnikom, pa API vraća šifre, a tekst na srpskom je u posebnom fajlu. Proces sam proširila ispitima: ispitni rokovi, prijava i odjava, rezultati i konačna ocena, a stanje studenta sada uključuje i da li je predmet položen. Preporuka je postala opšta: pored tačne akcije sadrži i opis objekta po kom se on može pronaći na stranici (npr. januarski rok), stranicu sa spiskom takvih objekata i rok, a dodata je i preporuka preko svih kurseva studenta. Skup scenarija za evaluaciju proširila sam sa šest šablona za ispite (84 scenarija po skupu).

Napravila sam React front: prijava, kursevi, stranice sa spiskovima (obaveštenja, materijali, zadaci, ispiti) i stranica za svaki objekat, kao i nastavničke forme. Nijedna forma nije pisana ručno, nego se pravi iz opisa koji vraća backend, a svaka stranica izlaže opis svojih formi za budući automatizator. Na vrhu je traka sa preporukom koja vodi na pravu stranicu, a preuzimanje materijala zaista preuzima fajl.

## Nedelja 11 (14.12. - 20.12.)

Počela sam semantički sloj za predmet iz semantičkog veba. Napravila sam osnovnu ontologiju (klase za proces i za domen kursa, povezane sa schema.org, PROV-O, SKOS i xAPI) i generator koji iz YAML modela procesa pravi ontologiju procesa, tako da YAML ostaje jedini izvor istine. Ispravnost ontologije proveravam SHACL pravilima, a sedam kompetencijskih pitanja u SPARQL-u pokazuje šta se iz nje može saznati. Reasoner HermiT potvrđuje da je ontologija konzistentna.

Napravila sam automatizator preporučene akcije na frontu. Na klik "Uradi umesto mene" otvara stranicu, objekat nalazi direktno ili po opisu na stranici sa spiskom, vidljivo popunjava formu, za akcije koje menjaju podatke traži potvrdu i izvršava ih kao agent, a panel u uglu pokazuje svaki korak. Za semantički deo event log se izvozi kao PROV-O graf povezan sa ontologijom procesa, u kom je zabeleženo kada je agent radio u ime studenta, i kao xAPI izjave. SHACL proverava da agent nikada ne deluje bez zabeleženog ovlašćenja.

Po dogovoru sa asistentom semantički sloj sam uvela u srž sistema: agent će LMS videti kroz graf znanja. Za studenta i kurs graf spaja ontologiju, podatke kursa i istoriju studenta, reasoner izvodi posredne veze (zadatak kome treba lekcija 3 treba i lekcije na koje se ona oslanja), a kontekst za agenta se čita SPARQL upitima. U bazu sam dodala veze "lekcija se oslanja na lekciju" i "zadatku treba lekcija". Graf i backend nezavisno računaju gde se student nalazi i daju isti odgovor u svih 168 scenarija. Doprinos grafa meriću ablacijom: u evaluaciji isti agent dobija i kontekst bez grafa.

Napravila sam LLM agenta. Agent dobija kontekst iz grafa znanja i opis procesa iz ontologije, a bira samo među akcijama koje proces trenutno dozvoljava, pa ne može da preporuči ništa nedozvoljeno. Ako model ne odgovori ispravno, preporuku daje pravilo. Podržani su lokalni model (Ollama), Gemini i Claude, a odgovori se keširaju da bi merenja bila ponovljiva. U evaluaciju sam dodala jače pravilo koje gleda rokove, scenarije u kojima odgovor zavisi od veza među lekcijama i ablaciju: isti agent dobija i kontekst bez grafa. Celu dokumentaciju sam objedinila u jedan opis arhitekture, u kom je semantički sloj deo toka preporuke.

Prvo pokretanje agenta sa lokalnim modelom (Gemma 4 E4B) na 23 scenarija dalo je tačnost 0.87, bez nedozvoljenih preporuka, a rešeni su i scenariji sa vezama među lekcijama koje pravila ne rešavaju. Pošto je jedan odgovor trajao oko 160 sekundi, isključila sam razmišljanje modela i sažela upit. Napravila sam MCP server čiji se alati prave iz opisa formi, pa svaka nova forma postaje alat bez izmene servera. Akcije koje samo čitaju agent izvršava odmah, a one koje menjaju podatke čekaju u aplikaciji, gde ih korisnik potvrđuje i gleda kako ih automatizator izvršava. Usput sam omogućila da korisnik bude istovremeno prijavljen u aplikaciji i u MCP klijentu. Kada sam agenta uključila u aplikaciju, stranica je dugo čekala na lokalni model, a dva istovremena zahteva su rušila keš i SPARQL parser. Sada aplikacija odmah prikazuje preporuku pravila, model odlučuje u pozadini, a njegov izbor se prikaže kad stigne. Vremena u upitu su relativna ("za 7 dana"), pa se isti upit ponavlja i keš konačno radi. Isti skup sa uključenim razmišljanjem modela dao je tačnost 0.96 umesto 0.70, ali je odgovor trajao od 100 do 350 sekundi umesto oko 30. Bez razmišljanja model greši baš tamo gde treba povezati dve činjenice, na primer blizak rok i lekciju koja je potrebna za zadatak.
