"""Costruisce il file Excel/Google Sheets vuoto (struttura, formule, menu, formattazione).

Uso:  python tools/build_template.py output.xlsx
I dati CAI vengono poi caricati dallo script di sincronizzazione.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from monitor.schema import *   # noqa: F401,F403
from monitor.schema import (SHEETS, ORDER, LISTS, LIST_COL, lref, L, LET, formulas, DATE, NUM, EUR,
                            NAVY, GREY, GREEN, FN, D, STATO_SHEET, STATO_LABELS)

OUT = sys.argv[1] if len(sys.argv) > 1 else "Monitor_Adozioni.xlsx"

# ---------------------------------------------------------------- STILI
def font(**kw): return Font(name=FN, size=kw.pop("size",10), **kw)
def fill(c): return PatternFill("solid", start_color=c, end_color=c)
thin = Side(style="thin", color="D9D9D9")
HDR_AL = Alignment(horizontal="center", vertical="center", wrap_text=True)
BODY_AL = Alignment(vertical="top", wrap_text=True)

wb = Workbook()
ws0 = wb.active; ws0.title = "LEGGIMI"

def dv_ref(spec):
    if spec.startswith("@"):
        s, k = spec[1:].split(".")
        return f"{s}!${L(s,k)}$2:${L(s,k)}${SHEETS[s]['maxrow']}"
    return lref(spec)

for name in ORDER:
    sp = SHEETS[name]; ws = wb.create_sheet(name)
    ws.sheet_properties.tabColor = sp["color"]
    n = len(sp["cols"]); mr = sp["maxrow"]
    for i, c in enumerate(sp["cols"], start=1):
        cell = ws.cell(row=1, column=i, value=c["h"])
        cell.font = font(bold=True, color="FFFFFF")
        cell.fill = fill(GREY if (c["kind"]=="f" and name!="CONFRONTO") else sp["color"])
        cell.alignment = HDR_AL
        ws.column_dimensions[get_column_letter(i)].width = c["w"]
    ws.row_dimensions[1].height = 44
    # righe di dati
    for r in range(2, mr+1):
        fm = formulas(name, r)
        for i, c in enumerate(sp["cols"], start=1):
            if c["kind"] == "f":
                v = fm[c["k"]]
            elif r == 2 or (name == "COSTI" and r <= 4):
                v = None
            else:
                v = None
            if v is not None:
                cell = ws.cell(row=r, column=i, value=v)
                cell.font = font()
                cell.alignment = BODY_AL
                if c["nf"]: cell.number_format = c["nf"]
            elif c["nf"]:
                ws.cell(row=r, column=i).number_format = c["nf"]
                ws.cell(row=r, column=i).alignment = BODY_AL
    ws.freeze_panes = "C2" if name in ("CONFRONTO","ENTE_PAESE","COSTI","STATISTICHE") else "B2"
    ws.auto_filter.ref = f"A1:{get_column_letter(n)}{mr}"
    # validazioni
    for i, c in enumerate(sp["cols"], start=1):
        if c["dv"]:
            dv = DataValidation(type="list", formula1=dv_ref(c["dv"]), allow_blank=True,
                                showErrorMessage=True, errorStyle="warning",
                                errorTitle="Valore non in elenco", error="Scegli un valore dall'elenco (foglio LISTE).")
            ws.add_data_validation(dv)
            dv.add(f"{get_column_letter(i)}2:{get_column_letter(i)}{mr}")
    # stato dato: evidenziazione
    if "stato" in LET[name]:
        col = L(name,"stato")
        rg = f"{col}2:{col}{mr}"
        key = "stato"
        if name == "FONTI":
            ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"ERRORE"'], fill=fill("FFC7CE"), font=font(color="9C0006")))
            ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"MODIFICATA - DA ANALIZZARE"'], fill=fill("FFEB9C"), font=font(color="9C5700")))
        else:
            ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"DA VERIFICARE"'], fill=fill("FFEB9C"), font=font(color="9C5700")))
            ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"NON PUBBLICATO"'], fill=fill("E7E6E6"), font=font(color="595959")))
    if name == "ENTE_PAESE":
        rg = f'{L(name,"oper")}2:{L(name,"oper")}{mr}'
    if name == "DA_VERIFICARE":
        rg = f'{L(name,"dec")}2:{L(name,"dec")}{mr}'
        ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"IN ATTESA"'], fill=fill("FFEB9C"), font=font(color="9C5700")))
        ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"APPROVA"'], fill=fill("C6EFCE"), font=font(color="006100")))
        ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"RIFIUTA"'], fill=fill("FFC7CE"), font=font(color="9C0006")))
    if name in ("CONFRONTO","ENTE_PAESE"):
        key = "oper"
        rg = f"{L(name,key)}2:{L(name,key)}{mr}"
        ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"OPERATIVO"'], fill=fill("C6EFCE"), font=font(color="006100")))
        for bad in ('"SOSPESO"','"NON OPERATIVO"'):
            ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=[bad], fill=fill("FFC7CE"), font=font(color="9C0006")))
        for mid in ('"IN ATTESA ACCREDITAMENTO"','"ACCREDITAMENTO IN RINNOVO"'):
            ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=[mid], fill=fill("FFEB9C"), font=font(color="9C5700")))
        k2 = "nuovi"
        rg2 = f"{L(name,k2)}2:{L(name,k2)}{mr}"
        ws.conditional_formatting.add(rg2, CellIsRule(operator="equal", formula=['"NO"'], fill=fill("FFC7CE"), font=font(color="9C0006")))
        ws.conditional_formatting.add(rg2, CellIsRule(operator="equal", formula=['"SI"'], fill=fill("C6EFCE"), font=font(color="006100")))
    if name == "CONFRONTO":
        rg = f'{L(name,"ver")}2:{L(name,"ver")}{mr}'
        ws.conditional_formatting.add(rg, CellIsRule(operator="greaterThan", formula=["0"], fill=fill("FFEB9C"), font=font(color="9C5700")))

# riga/e di esempio (valori, in grigio corsivo)
EX_FONT = font(italic=True, color="7F7F7F")
def put_example(name, r, overrides=None):
    sp = SHEETS[name]
    for i, c in enumerate(sp["cols"], start=1):
        if c["kind"] != "in": continue
        v = (overrides or {}).get(c["k"], c["ex"])
        if v is None: continue
        cell = wb[name].cell(row=r, column=i, value=v)
        cell.font = EX_FONT; cell.alignment = BODY_AL
        if c["nf"]: cell.number_format = c["nf"]
for nm in ["DA_VERIFICARE","MODIFICHE"]:
    put_example(nm, 2)
put_example("COSTI", 2)
put_example("COSTI", 3, dict(id="CST-0002", p="PAE-000", amb="PAESE", cat="ESTERO", voce="Procedura estero", min=7000, note=None, incl="SI"))
put_example("COSTI", 4, dict(id="CST-0003", p="PAE-000", amb="PAESE", cat="POST-ADOZIONE", voce="Relazione post-adozione",
                             cond="Primo minore", min=150, base="PER RELAZIONE", qta=4, note=None, fase="Alla consegna di ogni relazione"))

# ---------------------------------------------------------------- LISTE
wl = wb.create_sheet("LISTE"); wl.sheet_properties.tabColor = GREY
for name, vals in LISTS.items():
    c = LIST_COL[name]
    h = wl[f"{c}1"]; h.value = name; h.font = font(bold=True, color="FFFFFF"); h.fill = fill(GREY); h.alignment = HDR_AL
    wl.column_dimensions[c].width = 26
    for i, v in enumerate(vals, start=2):
        wl[f"{c}{i}"] = v; wl[f"{c}{i}"].font = font()
wl.row_dimensions[1].height = 36; wl.freeze_panes = "A2"

# ---------------------------------------------------------------- SCHEMA
wsch = wb.create_sheet("SCHEMA"); wsch.sheet_properties.tabColor = GREY
hdr = ["Foglio","Colonna","Descrizione","Tipo","Chi scrive","Valori ammessi / riferimento"]
for i, h in enumerate(hdr, start=1):
    c = wsch.cell(row=1, column=i, value=h); c.font = font(bold=True, color="FFFFFF"); c.fill = fill(GREY); c.alignment = HDR_AL
for i, w in enumerate([16,32,70,10,14,36], start=1): wsch.column_dimensions[get_column_letter(i)].width = w
row = 2
for name in ORDER:
    for c in SHEETS[name]["cols"]:
        if c["kind"] == "f": who = "FORMULA"
        elif name in ("DA_VERIFICARE",) and c["k"] in ("dec","fin","rev","data_d"): who = "MANUALE"
        else: who = "SCRIPT o MANUALE"
        if c["nf"] == DATE or "mm" in (c["nf"] or "") and "yy" in (c["nf"] or ""): tipo = "DATA"
        elif c["nf"] in (EUR, NUM, "0"): tipo = "NUMERO"
        elif "URL" in c["h"] or c["k"] in ("url","sito"): tipo = "URL"
        elif c["dv"]: tipo = "LISTA"
        else: tipo = "TESTO"
        ref = ""
        if c["dv"]:
            ref = c["dv"][1:].replace(".", " > ") if c["dv"].startswith("@") else "LISTE > " + c["dv"]
        vals = [name, c["h"], c["d"], tipo, who, ref]
        for i, v in enumerate(vals, start=1):
            cell = wsch.cell(row=row, column=i, value=v); cell.font = font(); cell.alignment = BODY_AL
        row += 1
wsch.freeze_panes = "A2"; wsch.auto_filter.ref = f"A1:F{row-1}"


# ---------------------------------------------------------------- LEGGIMI
ws0.sheet_properties.tabColor = "ED7D31"
ws0.column_dimensions["A"].width = 26; ws0.column_dimensions["B"].width = 100
lines = [
 ("T","Monitor adozioni internazionali - confronto enti autorizzati",None),
 ("P","Strumento informativo per aiutare le coppie a confrontare gli enti autorizzati e i Paesi in cui operano.",None),
 ("W","AVVISO: i dati provengono dalla CAI e dai siti degli enti e possono essere incompleti o non aggiornati. La fonte ufficiale resta la CAI; prima di decidere contattare sempre l'ente. Ogni dato riporta fonte, data e stato di verifica.",None),
 ("S","Come è organizzato",None),
 ("R","CONFRONTO","Vista per le coppie: una riga per ente x Paese, con filtri. È TUTTA FORMULE: non scrivere qui."),
 ("R","ENTI","Anagrafica di ogni ente autorizzato (contatti, sedi, servizi)."),
 ("R","PAESI","Scheda CAI di ogni Paese (requisiti coppia, età, minori, viaggi)."),
 ("R","ENTE_PAESE","Una riga per ogni coppia ente x Paese: operatività, nuovi mandati, tempi, post-adozione."),
 ("R","COSTI","Una riga per voce di costo (Italia, estero, post-adozione...). Alimenta i totali di CONFRONTO."),
 ("R","STATISTICHE","Statistiche CAI per coppia ente x Paese (procedure, età media, attesa)."),
 ("R","FONTI","Elenco delle pagine/documenti da monitorare, con hash e stato."),
 ("R","DA_VERIFICARE","Coda di revisione: valori proposti dall'AI da approvare o rifiutare."),
 ("R","MODIFICHE","Registro storico di ogni variazione."),
 ("R","LISTE / SCHEMA","Elenchi dei menu a tendina e dizionario di tutte le colonne."),
 ("S","Legenda colori",None),
 ("R","Intestazione blu","Colonna da compilare (a mano o da script)."),
 ("R","Intestazione grigia","Colonna calcolata con formula: non modificare."),
 ("R","Intestazione verde","Foglio di consultazione (CONFRONTO)."),
 ("R","Giallo / grigio nelle celle","Giallo = DA VERIFICARE; grigio = NON PUBBLICATO."),
 ("S","Significato di 'Stato dato'",None),
 ("R","UFFICIALE CAI","Dato letto dalle pagine ufficiali CAI."),
 ("R","DICHIARATO DALL'ENTE","Dato pubblicato dall'ente sul proprio sito o nella carta dei servizi."),
 ("R","DA VERIFICARE","Estratto ma non ancora confermato da una persona. Non è affidabile finché non viene approvato."),
 ("R","NON PUBBLICATO","Cercato, ma la fonte non riporta l'informazione (diverso da 'non trovato')."),
 ("R","NON APPLICABILE","Il campo non ha senso per quel caso."),
 ("S","Regole da rispettare",None),
 ("R","1. ID","Ogni ente ha un ID ENT-xxx, ogni Paese PAE-xxx, ogni costo CST-xxxx. Gli ID non si cambiano né si riusano."),
 ("R","2. Una riga per coppia","In ENTE_PAESE e STATISTICHE una sola riga per ogni coppia ente x Paese. Lo storico va in MODIFICHE."),
 ("R","3. Costi","Ambito ITALIA = costo comune a tutti i Paesi dell'ente (ID Paese vuoto). Ambito PAESE = costo di quel Paese. Per importi FISSI compilare solo 'Importo min'. I totali di CONFRONTO sommano solo voci in EUR con 'Incluso nel totale stimato' = SI."),
 ("R","4. Date","Formato AAAA-MM-GG."),
 ("R","5. Testi","Riportare i requisiti come scritti dalla fonte, senza trasformare testo ambiguo in numeri."),
 ("R","6. Righe di esempio","Le righe in grigio corsivo di COSTI, DA_VERIFICARE e MODIFICHE (con ID ENT-000) sono ESEMPI FITTIZI: cancellarle prima di inserire dati reali. Gli altri fogli contengono dati reali."),
 ("S","Aggiornamento automatico",None),
 ("R","Come funziona","Uno script gira da solo su GitHub (ogni settimana), rilegge l'Albo CAI e i PDF statistici e aggiorna solo ciò che è cambiato. Ogni modifica è registrata nel foglio MODIFICHE."),
 ("R","Foglio STATO","Mostra la data dell'ultimo aggiornamento, l'esito e quante righe sono cambiate."),
 ("R","Cosa aggiorna da solo","ENTI, PAESI, ENTE_PAESE, STATISTICHE e le fonti CAI in FONTI. Non tocca formule, COSTI, DA_VERIFICARE né le tue note."),
 ("R","Come è tradotto l'Albo","Marker A o O = OPERATIVO; R = ACCREDITAMENTO IN RINNOVO; S = SOSPESO; assente (elenco 'non accreditati o non operativi') = NON OPERATIVO. Il valore originale resta in 'Stato originale CAI'. Marker X o casi ambigui = DA VERIFICARE."),
 ("R","Se qualcosa sparisce","Le coppie che escono dall'Albo diventano rapporto STORICO e DA VERIFICARE; gli enti diventano CANCELLATO. Nulla viene cancellato."),
 ("R","Le tue revisioni","Se il dato CAI di una coppia non cambia, il tuo stato e le tue note restano come li hai messi."),
 ("R","Non ancora raccolti","Schede Paese CAI (requisiti coppia, età, minori), siti e costi degli enti, tempi dichiarati, post-adozione, età media e attesa media."),
 ("R","Privacy","Solo dati dell'organizzazione (sede, contatti, sito). Legali rappresentanti e notai dell'Albo non vengono riportati."),
 ("S","Come importare in Google Sheets",None),
 ("R","Passo 1","Google Drive > Nuovo > Caricamento di file > scegli questo .xlsx."),
 ("R","Passo 2","Apri il file con Fogli Google (clic destro > Apri con > Fogli Google), poi File > Salva come Google Fogli."),
 ("R","Passo 3","Controlla che CONFRONTO mostri una riga per ogni coppia ente x Paese e che i menu a tendina funzionino."),
 ("R","Passo 4","Cancella le righe di esempio e condividi il foglio in sola lettura, tenendo la modifica solo per te."),
 ("S","Capienza prevista",None),
 ("P","CONFRONTO, ENTE_PAESE e STATISTICHE arrivano a 799 coppie; ENTI a 299 enti; PAESI a 199 Paesi; COSTI a 2.999 voci. Per superare questi limiti estendere le formule verso il basso e gli intervalli.",None),
]
r = 1
for t in lines:
    kind = t[0]
    if kind == "T":
        ws0.cell(row=r, column=1, value=t[1]).font = font(bold=True, size=16, color=NAVY); r += 2; continue
    if kind in ("P","W"):
        c = ws0.cell(row=r, column=1, value=t[1]); ws0.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
        c.alignment = Alignment(wrap_text=True, vertical="top"); ws0.row_dimensions[r].height = 30 if len(t[1])<150 else 46
        c.font = font(bold=(kind=="W"), color=("9C0006" if kind=="W" else "000000"))
        if kind == "W": c.fill = fill("FFF2CC")
        r += 2 if kind=="W" else 1; continue
    if kind == "S":
        r += 1
        c = ws0.cell(row=r, column=1, value=t[1]); c.font = font(bold=True, color="FFFFFF", size=11)
        for col in (1,2): ws0.cell(row=r, column=col).fill = fill(NAVY)
        r += 1; continue
    a = ws0.cell(row=r, column=1, value=t[1]); b = ws0.cell(row=r, column=2, value=t[2])
    a.font = font(bold=True); b.font = font()
    a.alignment = Alignment(vertical="top", wrap_text=True); b.alignment = Alignment(vertical="top", wrap_text=True)
    if len(t[2]) > 100: ws0.row_dimensions[r].height = 14 * (len(t[2]) // 100 + 1)
    r += 1
ws0.sheet_view.showGridLines = False

# ---- foglio STATO (compilato dallo script)
wst = wb.create_sheet(STATO_SHEET); wst.sheet_properties.tabColor = GREEN
wst.column_dimensions["A"].width = 46; wst.column_dimensions["B"].width = 70
c = wst.cell(row=1, column=1, value="Stato dell'aggiornamento automatico"); c.font = font(bold=True, color="FFFFFF"); c.fill = fill(GREEN)
wst.cell(row=1, column=2).fill = fill(GREEN)
for i, lab in enumerate(STATO_LABELS, start=2):
    a = wst.cell(row=i, column=1, value=lab); a.font = font(bold=True)
    b = wst.cell(row=i, column=2, value="(non ancora aggiornato)" if i == 2 else None); b.font = font(); b.alignment = Alignment(horizontal="left", wrap_text=True)
wst.sheet_view.showGridLines = False
wb._sheets = [wb[n] for n in ["LEGGIMI", STATO_SHEET] + ORDER + ["LISTE","SCHEMA"]]
wb.save(OUT)
print("template salvato:", OUT)
