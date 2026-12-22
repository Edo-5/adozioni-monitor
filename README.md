# Monitor adozioni internazionali

Tiene aggiornato un foglio Google con gli enti autorizzati CAI, i Paesi in cui operano e le statistiche CAI,
in modo che le coppie possano confrontarli. Tutto gratuito.

**Cosa fa da solo, ogni lunedì:** rilegge l'Albo CAI e i PDF statistici, confronta con il foglio e scrive
solo le differenze. Ogni modifica finisce nel foglio `MODIFICHE`. Il foglio `STATO` dice quando è stato
aggiornato l'ultima volta.

**Cosa non fa (ancora):** schede Paese CAI, costi e dati dei siti degli enti. Si aggiungono a parte.

---

## Installazione (una volta sola, circa 40 minuti)

### Parte A. Il foglio Google

1. Apri [drive.google.com](https://drive.google.com), clic su **Nuovo → Caricamento di file** e scegli `Monitor_Adozioni.xlsx`.
2. Fai doppio clic sul file caricato, poi **File → Salva come Google Fogli**. Usa il nuovo file Google Fogli, non l'.xlsx.
3. Copia l'**ID del foglio** dall'indirizzo: `https://docs.google.com/spreadsheets/d/`**`QUESTO_È_L_ID`**`/edit`. Ti servirà dopo.

### Parte B. L'account tecnico di Google (gratuito)

Serve per far scrivere lo script nel foglio senza usare la tua password.

1. Vai su [console.cloud.google.com](https://console.cloud.google.com) con il tuo account Google.
2. In alto, clic sul selettore di progetto → **Nuovo progetto** → nome `adozioni-monitor` → **Crea**.
3. Menu ☰ → **API e servizi → Libreria** → cerca **Google Sheets API** → **Abilita**.
4. Menu ☰ → **IAM e amministrazione → Account di servizio** → **Crea account di servizio** → nome `monitor` → **Crea e continua** → salta i ruoli → **Fine**.
5. Clic sull'account appena creato → scheda **Chiavi** → **Aggiungi chiave → Crea nuova chiave → JSON → Crea**. Si scarica un file `.json`: **è una password, non condividerlo e non metterlo nel repository.**
6. Copia l'indirizzo email dell'account (finisce con `.iam.gserviceaccount.com`).
7. Torna al foglio Google → **Condividi** → incolla quell'email → ruolo **Editor** → togli la spunta "Avvisa le persone" → **Condividi**.

### Parte C. GitHub

1. Crea un account su [github.com](https://github.com) se non ce l'hai.
2. **New repository** → nome `adozioni-monitor` → **Public** → **Create repository**.
   (Public = minuti di esecuzione illimitati. Se preferisci Private funziona lo stesso: ogni esecuzione dura pochi minuti, ma verifica la quota del tuo piano in Settings → Billing.)
3. Carica i file: nella pagina del repository **Add file → Upload files** e trascina **tutto il contenuto** di questa cartella
   (comprese le cartelle `monitor`, `pipeline`, `tools`, `tests`, `data` e la cartella nascosta `.github`).
   - Se `.github` non si trascina perché nascosta: **Add file → Create new file**, scrivi come nome
     `.github/workflows/aggiorna-cai.yml` (la barra crea le cartelle), incolla il contenuto del file e **Commit**. Ripeti per `test.yml`.
4. **Settings → Secrets and variables → Actions → New repository secret**, due volte:
   - nome `SHEET_ID` → valore: l'ID copiato nella Parte A;
   - nome `GOOGLE_SERVICE_ACCOUNT_JSON` → valore: **tutto il contenuto** del file `.json` scaricato (aprilo con il Blocco note e copia tutto).
5. **Settings → Actions → General → Workflow permissions** → **Read and write permissions** → **Save**.

### Parte D. Prima esecuzione

1. Scheda **Actions** → a sinistra **Aggiorna dati CAI** → **Run workflow**.
2. **Prima prova:** lascia selezionata la spunta *dry_run* → **Run workflow**. Non scrive nulla: mostra solo cosa cambierebbe.
3. Quando è verde (2-5 minuti) clic sull'esecuzione → **aggiorna** → leggi il riquadro "Aggiorna il foglio dalla CAI": c'è un riepilogo con righe nuove, modificate e sparite.
4. Se il riepilogo ha senso, rilancia **senza** la spunta dry_run. Poi controlla nel foglio: `STATO` e `MODIFICHE`.

Da quel momento parte da solo ogni lunedì. Se un'esecuzione fallisce GitHub ti manda una mail.

---

## Come ragiona lo script (le regole di sicurezza)

- **Non scrive se qualcosa non torna.** Se la CAI cambia pagina, se i dati risultano incompleti (meno del 70% di quelli già nel foglio)
  o se la validazione interna fallisce, si ferma e il foglio resta com'era. Lo vedi nel log come `ABORT`.
- **Non cancella mai.** Una coppia sparita dall'Albo diventa rapporto `STORICO` e `DA VERIFICARE`; un ente sparito diventa `CANCELLATO`.
- **Non sovrascrive le tue revisioni.** Se il dato CAI di una coppia non cambia, stato e note che hai messo a mano restano.
- **Non svuota celle piene.** Se l'Albo non riporta più un contatto, il valore già nel foglio resta.
- **Tocca solo le colonne CAI** di `ENTI`, `PAESI`, `ENTE_PAESE`, `STATISTICHE` e `FONTI`. Formule, `COSTI`, `DA_VERIFICARE` e `MODIFICHE` (a parte le righe aggiunte) non vengono toccati.

Un'avvertenza: le colonne si riconoscono **per posizione**. Non spostare, inserire o eliminare colonne nei fogli che lo script scrive.
Per aggiungere colonne tue, mettile in fondo, dopo l'ultima.

## Se qualcosa non va

| Messaggio nel log | Significato | Cosa fare |
|---|---|---|
| `KeyError: 'SHEET_ID'` o `GOOGLE_SERVICE_ACCOUNT_JSON` | Segreto mancante | Parte C, punto 4 |
| `SpreadsheetNotFound` | ID sbagliato, oppure foglio non condiviso con l'account tecnico | Controlla l'ID e la condivisione (Parte B, punto 7) |
| `PERMISSION_DENIED` / `403` | Il foglio non è condiviso come **Editor** | Parte B, punto 7 |
| `Google Sheets API has not been used` | API non abilitata | Parte B, punto 3 |
| `esito: ABORT` | Protezione scattata: dati CAI non validi o incompleti | Leggi il `motivo`; il foglio non è stato toccato. Riprova più tardi |
| `Refresh CAI bloccato: ... semantic queue` | Nell'Albo c'è un nome (di Paese o ente) che il motore non riconosce | Il foglio non è stato toccato. Conserva il log e fai analizzare il caso |
| `Lettura CAI non riuscita dopo 3 tentativi` | Sito CAI irraggiungibile o pagina cambiata | Riprova; se si ripete, il formato del sito è cambiato |
| `Foglio ... pieno` | Superata la capienza (799 coppie, 299 enti, 199 Paesi) | Estendere formule e intervalli |

## Per chi vuole sviluppare

```
monitor/schema.py     colonne di ogni foglio (fonte unica: costruttore e script la condividono)
monitor/transform.py  dall'Albo/PDF CAI alle righe del foglio (testato)
monitor/sync.py       confronto e scrittura con le regole di sicurezza
monitor/backends.py   Google Sheets e file Excel
monitor/run.py        avvio
pipeline/             motore di lettura CAI (Albo + PDF), con le sue validazioni
tools/build_template.py   ricrea il foglio vuoto
tests/                30 test (python -m pytest tests -q)
```

Prova offline senza toccare Google: `python -m monitor.run --xlsx copia.xlsx --artifacts-dir tests/golden`.
