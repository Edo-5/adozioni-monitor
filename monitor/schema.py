"""Schema condiviso: fonte unica delle colonne di ogni foglio.

Usato sia dal costruttore del template (tools/build_template.py) sia dallo script di
sincronizzazione (monitor/sync.py), così le posizioni delle colonne non possono divergere.
"""
import datetime as dt
from openpyxl.utils import get_column_letter

FN = "Arial"
NAVY, GREY, GREEN = "1F3864", "595959", "1F6F5C"
D = dt.date

# ---------------------------------------------------------------- LISTE
LISTS = {
 "Stato dato": ["UFFICIALE CAI", "DICHIARATO DALL'ENTE", "DA VERIFICARE", "NON PUBBLICATO", "NON APPLICABILE"],
 "Rapporto con l'ente": ["ATTUALE", "STORICO", "AUTORIZZATO MA NON OPERATIVO"],
 "Operatività": ["OPERATIVO", "NON OPERATIVO", "SOSPESO", "IN ATTESA ACCREDITAMENTO", "ACCREDITAMENTO IN RINNOVO"],
 "SI/NO/ND": ["SI", "NO", "ND"],
 "Single": ["SI", "NO", "CON LIMITAZIONI", "ND"],
 "Categoria costo": ["ITALIA", "ESTERO", "POST-ADOZIONE", "FORMAZIONE", "TRADUZIONI E LEGALIZZAZIONI", "VIAGGI E SOGGIORNO", "ALTRO"],
 "Ambito costo": ["ITALIA", "PAESE"],
 "Tipo importo": ["FISSO", "RANGE", "VARIABILE", "NON QUANTIFICATO"],
 "Base di calcolo": ["TOTALE", "PER COPPIA", "PER MINORE", "PER FASCICOLO AGGIUNTIVO", "PER RELAZIONE", "PER GIORNO", "PER PERSONA"],
 "Valuta": ["EUR", "USD", "ALTRA"],
 "Tipo fonte": ["CAI ALBO", "CAI SCHEDA PAESE", "CAI STATISTICHE", "SITO ENTE - COSTI", "SITO ENTE - PAESI", "SITO ENTE - REQUISITI", "CARTA DEI SERVIZI", "ALTRO"],
 "Formato": ["HTML", "PDF", "XLSX", "DOCX", "ALTRO"],
 "Metodo estrazione": ["PARSER CAI", "AI", "MANUALE"],
 "Frequenza controllo": ["GIORNALIERA", "SETTIMANALE", "MENSILE", "MANUALE"],
 "Stato fonte": ["OK", "MODIFICATA - DA ANALIZZARE", "ERRORE", "URL MANCANTE", "DA CLASSIFICARE"],
 "Decisione": ["IN ATTESA", "APPROVA", "RIFIUTA", "MODIFICA"],
 "Confidenza": ["ALTA", "MEDIA", "BASSA"],
 "Continente": ["AFRICA", "AMERICA", "ASIA", "EUROPA", "OCEANIA"],
 "Stato ente in Albo": ["ATTIVO", "SOSPESO", "CANCELLATO", "ND"],
 "Origine modifica": ["PARSER CAI", "AI", "MANUALE"],
 "Foglio destinazione": ["ENTI", "PAESI", "ENTE_PAESE", "COSTI", "STATISTICHE"],
 "SI/NO": ["SI", "NO"],
}
LIST_COL = {n: get_column_letter(i + 1) for i, n in enumerate(LISTS)}
def lref(name):
    c = LIST_COL[name]
    return f"LISTE!${c}$2:${c}${len(LISTS[name]) + 1}"

# ---------------------------------------------------------------- SPEC
# (key, header, width, kind 'in'|'f', dv, numfmt, descrizione, esempio)
def C(k, h, w, kind="in", dv=None, nf=None, d="", ex=None):
    return dict(k=k, h=h, w=w, kind=kind, dv=dv, nf=nf, d=d, ex=ex)
DATE, NUM, EUR = "yyyy-mm-dd", "#,##0.##", "#,##0"

SHEETS = {}
SHEETS["ENTI"] = dict(maxrow=300, color=NAVY, cols=[
 C("id","ID ente",11,d="Identificativo univoco (ENT-001, ENT-002...). Non riusare mai un ID.",ex="ENT-000"),
 C("nome","Nome ente",38,d="Denominazione ufficiale come da Albo CAI.",ex="ENTE ESEMPIO ETS"),
 C("forma","Forma giuridica",16,d="ETS, ODV, APS, fondazione, cooperativa, ente pubblico...",ex="ETS"),
 C("stato_albo","Stato in Albo",13,dv="Stato ente in Albo",d="Stato dell'ente nell'Albo CAI.",ex="ATTIVO"),
 C("data_aut","Data autorizzazione CAI",14,nf=DATE,d="Data di autorizzazione/iscrizione all'Albo.",ex=D(2020,1,15)),
 C("sito","Sito ufficiale",30,d="URL del sito dell'ente.",ex="https://www.example.org"),
 C("sede_legale","Sede legale",32,d="Indirizzo sede legale.",ex="Via Roma 1, 20100 Milano (MI)"),
 C("sedi_op","Sedi operative in Italia",32,d="Elenco sedi operative (città / regione).",ex="Milano; Roma; Bari"),
 C("aree","Regioni / aree di operatività",32,d="Aree territoriali in cui l'ente opera, come da Albo CAI.",ex="Lombardia; Lazio; Puglia"),
 C("email","Email",26,ex="info@example.org"),
 C("pec","PEC",26,ex="ente@pec.example.org"),
 C("tel","Telefono",16,ex="02 0000000"),
 C("carta","Carta dei servizi (URL)",28,d="Link al PDF o alla pagina della carta dei servizi.",ex="https://www.example.org/carta-servizi.pdf"),
 C("pag_costi","Pagina costi (URL)",28,d="Pagina del sito con i costi.",ex="https://www.example.org/costi"),
 C("form_pre","Formazione pre-adozione",12,dv="SI/NO/ND",d="L'ente offre formazione pre-adozione?",ex="SI"),
 C("desc_percorso","Percorso e formazione (sintesi)",38,d="Sintesi del percorso: incontri, durata, modalità.",ex="Ciclo di 4 incontri di gruppo prima dell'incarico."),
 C("post","Servizi post-adozione",12,dv="SI/NO/ND",d="L'ente offre servizi post-adozione?",ex="SI"),
 C("desc_post","Servizi post-adozione (sintesi)",38,d="Sintesi dei servizi post-adozione.",ex="Sostegno psicologico e gruppi di genitori."),
 C("n_paesi","Paesi operativi",10,"f",d="Numero di Paesi con operatività = OPERATIVO (calcolato da ENTE_PAESE)."),
 C("fonte_cai","Fonte CAI (URL)",28,d="Pagina CAI da cui proviene la scheda ente.",ex="https://www.example.org/albo-cai/ente-esempio"),
 C("ultimo","Ultimo controllo",13,nf=DATE,d="Data dell'ultimo controllo delle fonti.",ex=D(2026,12,20)),
 C("stato","Stato dato",19,dv="Stato dato",d="Livello di affidabilità del dato (vedi LEGGIMI).",ex="UFFICIALE CAI"),
 C("note","Note",30,ex="ESEMPIO - cancellare questa riga"),
 C("id_cai","ID CAI (tecnico)",26,d="Identificativo dell'estrazione CAI: serve allo script per riconoscere la riga. Non modificare."),
])
SHEETS["PAESI"] = dict(maxrow=200, color=NAVY, cols=[
 C("id","ID Paese",11,d="Identificativo univoco (PAE-001...).",ex="PAE-000"),
 C("paese","Paese",24,d="Nome del Paese come da scheda CAI.",ex="Paese Esempio"),
 C("cont","Continente",12,dv="Continente",ex="EUROPA"),
 C("aja","Convenzione Aja",11,dv="SI/NO/ND",d="Il Paese ha ratificato la Convenzione dell'Aja 1993?",ex="SI"),
 C("stato_cai","Stato CAI (Convenzione dell'Aja)",34,d="Testo della scheda CAI sulla ratifica della Convenzione dell'Aja, riportato com'è.",ex="Aggiornata al 10/12/2025"),
 C("req","Requisiti della coppia (testo CAI)",38,d="Sezione 'Requisiti degli aspiranti genitori adottivi' della scheda CAI, riportata com'è.",ex="Coppie sposate da almeno 3 anni."),
 C("eta","Età adottanti",26,d="Età minima/massima degli adottanti, come scritto dalla fonte.",ex="Tra 25 e 50 anni."),
 C("matr","Matrimonio",22,ex="Richiesto; minimo 3 anni."),
 C("single","Single",14,dv="Single",d="Adozione per persone singole.",ex="NO"),
 C("figli","Figli presenti",24,d="Figli biologici/adottivi: ostacolo o no.",ex="Non costituiscono ostacolo."),
 C("eta_min","Requisiti dei minori (testo CAI)",30,d="Sezione 'Requisiti dei minori adottandi' della scheda CAI, riportata com'è.",ex="Da 3 a 10 anni."),
 C("fratrie","Fratrie",20,ex="Fratrie fino a 3."),
 C("sn","Minori con bisogni speciali (testo CAI)",30,d="Sezione 'Minori con bisogni speciali' della scheda CAI, riportata com'è.",ex="Minori con bisogni speciali: sì, con idoneità."),
 C("viaggi","Viaggi e permanenza",30,ex="Due viaggi, in totale circa 30 giorni."),
 C("note","Note",30,ex="ESEMPIO - cancellare questa riga"),
 C("n_enti","Enti operativi",10,"f",d="Numero di enti con operatività = OPERATIVO su questo Paese (calcolato)."),
 C("fonte_cai","Fonte CAI (URL)",28,ex="https://www.example.org/cai/paese-esempio"),
 C("mod","Ultima modifica rilevata",14,nf=DATE,d="Data in cui l'hash della scheda CAI è cambiato.",ex=D(2026,9,10)),
 C("ultimo","Ultimo controllo",13,nf=DATE,ex=D(2026,12,20)),
 C("stato","Stato dato",19,dv="Stato dato",ex="UFFICIALE CAI"),
 C("id_cai","ID CAI (tecnico)",18,d="Identificativo dell'estrazione CAI. Non modificare."),
 C("procedura","Procedura e passaggi (testo CAI)",40,d="Sezione 'Passaggi della procedura' della scheda CAI, riportata com'è."),
 C("post_ad","Post-adozione (testo CAI)",40,d="Sezione 'Post-adozione' della scheda CAI, riportata com'è."),
 C("autorita","Autorità Centrale (testo CAI)",34,d="Sezione 'Autorità Centrale' della scheda CAI."),
 C("altro","Altre sezioni della scheda CAI",40,d="Sezioni della scheda CAI non classificate sopra (es. viaggi, costi), con il loro titolo."),
 C("pdf","Scheda Paese in PDF (URL)",34,d="Collegamento al PDF della scheda CAI."),
])
SHEETS["ENTE_PAESE"] = dict(maxrow=800, color=NAVY, cols=[
 C("e","ID ente",11,dv="@ENTI.id",d="Chiave: ente.",ex="ENT-000"),
 C("en","Nome ente",34,"f",d="Calcolato da ENTI."),
 C("p","ID Paese",11,dv="@PAESI.id",d="Chiave: Paese. Una riga per ogni coppia ente x Paese.",ex="PAE-000"),
 C("pn","Paese",22,"f",d="Calcolato da PAESI."),
 C("rapp","Rapporto con l'ente",20,dv="Rapporto con l'ente",ex="ATTUALE"),
 C("oper","Operatività",20,dv="Operatività",d="Stato operativo dell'ente su questo Paese (sintesi normalizzata).",ex="OPERATIVO"),
 C("stato_cai","Stato originale CAI",26,d="Stato come classificato dall'estrazione dell'Albo CAI (marker A, O, R, S, X o assente).",ex="ACCREDITATO_OPERATIVO"),
 C("nuovi","Accetta nuovi mandati",12,dv="SI/NO/ND",d="L'ente accetta nuove coppie per questo Paese?",ex="SI"),
 C("req_ente","Requisiti aggiuntivi dell'ente",34,d="Requisiti dell'ente ulteriori rispetto a quelli del Paese.",ex="Nessuno oltre ai requisiti del Paese."),
 C("tempi","Tempi dichiarati dall'ente",26,d="Tempi stimati dall'ente (testo come scritto).",ex="24-36 mesi dall'incarico."),
 C("n_viaggi","N. viaggi richiesti",9,nf="0",ex=2),
 C("perm","Permanenza all'estero",24,ex="Circa 30 giorni totali."),
 C("n_post","Post-adozione: n. relazioni",10,nf="0",d="Numero di relazioni post-adozione richieste.",ex=4),
 C("post","Post-adozione: durata e note",28,ex="Relazioni a 6, 12, 24, 36 mesi."),
 C("rapp_est","Rappresentante / sede estera",26,ex="Ufficio locale a Capitale Esempio."),
 C("f_cai","Fonte CAI (URL)",28,ex="https://www.example.org/albo-cai/ente-esempio"),
 C("f_ente","Fonte ente (URL)",28,ex="https://www.example.org/paesi/paese-esempio"),
 C("data_f","Data fonte",12,nf=DATE,d="Data di pubblicazione/aggiornamento della fonte, se nota.",ex=D(2026,6,1)),
 C("ultimo","Ultimo controllo",13,nf=DATE,ex=D(2026,12,20)),
 C("stato","Stato dato",19,dv="Stato dato",ex="DICHIARATO DALL'ENTE"),
 C("note","Note",30,ex="ESEMPIO - cancellare questa riga"),
 C("id_cai","ID CAI (tecnico)",26,d="Identificativo dell'estrazione CAI. Non modificare."),
])
SHEETS["COSTI"] = dict(maxrow=3000, color=NAVY, cols=[
 C("id","ID costo",11,d="Identificativo univoco (CST-0001...).",ex="CST-0001"),
 C("e","ID ente",11,dv="@ENTI.id",ex="ENT-000"),
 C("en","Nome ente",30,"f"),
 C("p","ID Paese",11,dv="@PAESI.id",d="Lasciare VUOTO per i costi Italia (validi per tutti i Paesi dell'ente).",ex=None),
 C("pn","Paese",20,"f"),
 C("amb","Ambito",9,dv="Ambito costo",d="ITALIA = costo comune a tutti i Paesi dell'ente; PAESE = costo specifico di un Paese.",ex="ITALIA"),
 C("cat","Categoria",20,dv="Categoria costo",ex="ITALIA"),
 C("voce","Voce di costo",28,ex="Quota di iscrizione e pratica Italia"),
 C("cond","Condizione / casistica",26,ex="Standard"),
 C("tipo","Tipo importo",13,dv="Tipo importo",ex="FISSO"),
 C("min","Importo min",11,nf=EUR,d="Importo (minimo). Per FISSO compilare solo Min.",ex=6000),
 C("max","Importo max",11,nf=EUR,d="Importo massimo. Se vuoto, il totale usa Min.",ex=None),
 C("val","Valuta",8,dv="Valuta",ex="EUR"),
 C("base","Base di calcolo",20,dv="Base di calcolo",ex="TOTALE"),
 C("qta","Quantità",9,nf="0",d="Quante volte si applica la voce (es. 4 relazioni). Vuoto = 1.",ex=1),
 C("obbl","Obbligatorio",11,dv="SI/NO",ex="SI"),
 C("incl","Incluso nel totale stimato",12,dv="SI/NO",d="SI = entra nel totale di CONFRONTO. NO per voci opzionali o alternative.",ex="SI"),
 C("fase","Scadenza / fase di pagamento",24,ex="Alla firma del mandato"),
 C("fonte","Fonte (URL)",28,ex="https://www.example.org/costi"),
 C("data_f","Data fonte",12,nf=DATE,ex=D(2026,6,1)),
 C("ultimo","Ultimo controllo",13,nf=DATE,ex=D(2026,12,20)),
 C("stato","Stato dato",19,dv="Stato dato",ex="DICHIARATO DALL'ENTE"),
 C("note","Note",26,ex="ESEMPIO - cancellare queste righe"),
 C("tmin","Totale min",11,"f",nf=EUR,d="Importo min x quantità (calcolato)."),
 C("tmax","Totale max",11,"f",nf=EUR,d="Importo max (o min se vuoto) x quantità (calcolato)."),
])
SHEETS["STATISTICHE"] = dict(maxrow=800, color=NAVY, cols=[
 C("e","ID ente",11,dv="@ENTI.id"),
 C("en","Nome ente",34,"f"),
 C("p","ID Paese",11,dv="@PAESI.id"),
 C("pn","Paese",22,"f"),
 C("data_r","Data riferimento pendenti",13,nf=DATE,d="Data a cui si riferiscono le procedure pendenti (dal PDF CAI)."),
 C("pend","Procedure pendenti",11,nf="0",d="Procedure pendenti alla data di riferimento (PDF CAI)."),
 C("a_corr","Adozioni (periodo in corso)",12,nf="0",d="Adozioni del periodo più recente del PDF CAI. L'intestazione indica le date ed è aggiornata dallo script."),
 C("a_ult","Adozioni (ultimo anno completo)",12,nf="0",d="Adozioni dell'ultimo anno solare completo. L'intestazione indica l'anno."),
 C("a_prec","Adozioni (anno completo precedente)",12,nf="0",d="Adozioni dell'anno solare completo precedente. L'intestazione indica l'anno."),
 C("eta","Età media minore (anni)",11,nf=NUM,d="Dalla scheda statistica del Paese CAI (procedure concluse nell'anno indicato in intestazione). Vuoto = la CAI non ha il dato."),
 C("attesa","Attesa media (mesi)",11,nf=NUM,d="Dalla scheda statistica del Paese CAI (procedure concluse nell'anno indicato in intestazione). Vuoto = la CAI non ha il dato."),
 C("fonte","Fonte CAI (URL)",40),
 C("ultimo","Ultimo controllo",13,nf=DATE),
 C("stato","Stato dato",19,dv="Stato dato"),
 C("note","Note",34),
])
SHEETS["FONTI"] = dict(maxrow=1000, color=GREY, cols=[
 C("id","ID fonte",11,d="Identificativo univoco (FNT-0001...).",ex="FNT-0001"),
 C("tipo","Tipo fonte",24,dv="Tipo fonte",ex="SITO ENTE - COSTI"),
 C("e","ID ente",11,dv="@ENTI.id",d="Vuoto per fonti CAI generali.",ex="ENT-000"),
 C("en","Nome ente",30,"f"),
 C("p","ID Paese",11,dv="@PAESI.id",ex=None),
 C("pn","Paese",20,"f"),
 C("url","URL",42,ex="https://www.example.org/costi"),
 C("fmt","Formato",9,dv="Formato",ex="HTML"),
 C("met","Metodo estrazione",14,dv="Metodo estrazione",ex="AI"),
 C("freq","Frequenza controllo",13,dv="Frequenza controllo",ex="SETTIMANALE"),
 C("att","Attiva",8,dv="SI/NO",ex="SI"),
 C("hash","Hash ultimo contenuto",22,d="Impronta del contenuto: se cambia, la fonte va rianalizzata.",ex="a3f9c2e1..."),
 C("ultimo","Ultimo controllo",13,nf=DATE,ex=D(2026,12,20)),
 C("mod","Ultima modifica rilevata",13,nf=DATE,ex=D(2026,11,2)),
 C("stato","Stato fonte",24,dv="Stato fonte",ex="OK"),
 C("note","Note",26,ex="ESEMPIO - cancellare questa riga"),
])
SHEETS["DA_VERIFICARE"] = dict(maxrow=1000, color=GREY, cols=[
 C("id","ID verifica",11,ex="VRF-0001"),
 C("data","Data proposta",12,nf=DATE,ex=D(2026,12,20)),
 C("e","ID ente",11,dv="@ENTI.id",ex="ENT-000"),
 C("en","Nome ente",28,"f"),
 C("p","ID Paese",11,dv="@PAESI.id",ex="PAE-000"),
 C("pn","Paese",18,"f"),
 C("foglio","Foglio destinazione",14,dv="Foglio destinazione",ex="COSTI"),
 C("campo","Campo",20,ex="Importo min (CST-0001)"),
 C("att","Valore attuale",18,ex="6000"),
 C("prop","Valore proposto",18,ex="6600"),
 C("url","URL fonte",30,ex="https://www.example.org/costi"),
 C("cit","Citazione dalla fonte",40,d="Frase esatta della fonte che giustifica il valore.",ex="Quota di iscrizione: 6.600 euro."),
 C("conf","Confidenza",10,dv="Confidenza",ex="ALTA"),
 C("dec","Decisione",12,dv="Decisione",d="Si compila a mano: APPROVA, RIFIUTA o MODIFICA.",ex="IN ATTESA"),
 C("fin","Valore finale (se MODIFICA)",18),
 C("rev","Revisore",12),
 C("data_d","Data decisione",12,nf=DATE),
 C("note","Note",26,ex="ESEMPIO - cancellare questa riga"),
])
SHEETS["MODIFICHE"] = dict(maxrow=3000, color=GREY, cols=[
 C("ts","Data e ora",17,nf="yyyy-mm-dd hh:mm",ex=dt.datetime(2026,12,20,4,0)),
 C("f","ID fonte",11,ex="FNT-0001"),
 C("e","ID ente",11,ex="ENT-000"),
 C("p","ID Paese",11,ex="PAE-000"),
 C("foglio","Foglio",14,ex="COSTI"),
 C("campo","Campo",22,ex="Importo min (CST-0001)"),
 C("old","Valore precedente",20,ex="6000"),
 C("new","Valore nuovo",20,ex="6600"),
 C("orig","Origine",14,dv="Origine modifica",ex="AI"),
 C("vrf","ID verifica",11,ex="VRF-0001"),
 C("note","Note",30,ex="ESEMPIO - cancellare questa riga"),
])
SHEETS["CONFRONTO"] = dict(maxrow=800, color=GREEN, cols=[
 C("ente","Ente",34,"f"), C("paese","Paese",22,"f"), C("cont","Continente",12,"f"),
 C("rapp","Rapporto con l'ente",18,"f"), C("oper","Operatività",20,"f"), C("nuovi","Accetta nuovi mandati",12,"f"),
 C("aja","Convenzione Aja",11,"f"), C("single","Single",14,"f"),
 C("req","Requisiti della coppia (CAI)",40,"f"), C("eta","Età adottanti",26,"f"), C("eta_min","Requisiti dei minori (CAI)",36,"f"),
 C("req_ente","Requisiti aggiuntivi dell'ente",30,"f"), C("tempi","Tempi dichiarati dall'ente",24,"f"),
 C("attesa","Attesa media CAI (mesi)",11,"f",nf=NUM), C("eta_med","Età media minore CAI (anni)",11,"f",nf=NUM), C("pend","Procedure pendenti (CAI)",11,"f",nf="0"), C("a_ult","Adozioni ultimo anno completo (CAI)",12,"f",nf="0"),
 C("c_it","Costi Italia min (EUR)",12,"f",nf=EUR), C("c_pa","Costi Paese min (EUR)",12,"f",nf=EUR),
 C("t_min","Totale stimato min (EUR)",13,"f",nf=EUR), C("t_max","Totale stimato max (EUR)",13,"f",nf=EUR),
 C("nq","Voci non quantificate",11,"f",nf="0"), C("npost","Post-adozione: n. relazioni",11,"f",nf="0"),
 C("sito","Sito ente",28,"f"), C("ver","Campi da verificare",11,"f",nf="0"), C("ultimo","Ultimo controllo",13,"f",nf=DATE),
])

ORDER = ["CONFRONTO","ENTI","PAESI","ENTE_PAESE","COSTI","STATISTICHE","FONTI","DA_VERIFICARE","MODIFICHE"]
LET = {s: {c["k"]: get_column_letter(i+1) for i, c in enumerate(SHEETS[s]["cols"])} for s in SHEETS}
def L(s, k): return LET[s][k]
def rng(s, k, last=None):
    last = last or SHEETS[s]["maxrow"]
    return f"{s}!${L(s,k)}$2:${L(s,k)}${last}"

# ---------------------------------------------------------------- FORMULE
def lk(sheet_name, name_key, idcell, src_sheet, id_key="id", last=None):
    return (f'=IF({idcell}="","",IFERROR(INDEX({rng(src_sheet,name_key)},'
            f'MATCH({idcell},{rng(src_sheet,id_key)},0))&"","ID NON TROVATO"))')

def formulas(sheet, r):
    out = {}
    if sheet == "ENTI":
        out["n_paesi"] = (f'=IF(A{r}="","",COUNTIFS({rng("ENTE_PAESE","e")},A{r},{rng("ENTE_PAESE","oper")},"OPERATIVO"))')
    elif sheet == "PAESI":
        out["n_enti"] = (f'=IF(A{r}="","",COUNTIFS({rng("ENTE_PAESE","p")},A{r},{rng("ENTE_PAESE","oper")},"OPERATIVO"))')
    elif sheet == "ENTE_PAESE":
        out["en"] = lk(sheet,"nome",f'$A{r}',"ENTI")
        out["pn"] = lk(sheet,"paese",f'$C{r}',"PAESI")
    elif sheet in ("COSTI","STATISTICHE","FONTI","DA_VERIFICARE"):
        e = f'${L(sheet,"e")}{r}'; p = f'${L(sheet,"p")}{r}'
        out["en"] = lk(sheet,"nome",e,"ENTI")
        out["pn"] = lk(sheet,"paese",p,"PAESI")
        if sheet == "COSTI":
            mn, mx, q = f'{L(sheet,"min")}{r}', f'{L(sheet,"max")}{r}', f'{L(sheet,"qta")}{r}'
            out["tmin"] = f'=IF({mn}="","",{mn}*IF({q}="",1,{q}))'
            out["tmax"] = f'=IF({mn}="","",IF({mx}="",{mn},{mx})*IF({q}="",1,{q}))'
    elif sheet == "CONFRONTO":
        E = f'ENTE_PAESE!$A{r}'; P = f'ENTE_PAESE!$C{r}'
        def ep(k): return f'ENTE_PAESE!${L("ENTE_PAESE",k)}{r}'
        def txt(expr): return f'=IF({E}="","",{expr})'
        def pa(k): return f'IFERROR(INDEX({rng("PAESI",k)},MATCH({P},{rng("PAESI","id")},0))&"","")'
        out["ente"] = txt(ep("en")); out["paese"] = txt(ep("pn"))
        out["cont"] = txt(pa("cont"))
        out["rapp"] = txt(f'{ep("rapp")}&""'); out["oper"] = txt(f'{ep("oper")}&""'); out["nuovi"] = txt(f'{ep("nuovi")}&""')
        out["aja"] = txt(pa("aja")); out["single"] = txt(pa("single"))
        def tr(x, n=350):
            return f'IF(LEN({x})>{n},LEFT({x},{n})&"… (testo completo nel foglio PAESI)",{x})'
        out["req"] = txt(tr(pa("req"))); out["eta"] = txt(pa("eta")); out["eta_min"] = txt(tr(pa("eta_min")))
        out["req_ente"] = txt(f'{ep("req_ente")}&""'); out["tempi"] = txt(f'{ep("tempi")}&""')
        sE, sP = rng("STATISTICHE","e"), rng("STATISTICHE","p")
        def st(k):
            return (f'=IF({E}="","",IF(COUNTIFS({sE},{E},{sP},{P},{rng("STATISTICHE",k)},"<>")=0,"",'
                    f'SUMIFS({rng("STATISTICHE",k)},{sE},{E},{sP},{P})))')
        out["attesa"] = st("attesa"); out["eta_med"] = st("eta"); out["pend"] = st("pend"); out["a_ult"] = st("a_ult")
        cE, cP, cA = rng("COSTI","e"), rng("COSTI","p"), rng("COSTI","amb")
        cI, cV = rng("COSTI","incl"), rng("COSTI","val")
        def cost(amb, col):
            if amb == "ITALIA":
                cnt = f'COUNTIFS({cE},{E},{cA},"ITALIA")'
                sm = f'SUMIFS({rng("COSTI",col)},{cE},{E},{cA},"ITALIA",{cI},"SI",{cV},"EUR")'
            else:
                cnt = f'COUNTIFS({cE},{E},{cP},{P},{cA},"PAESE")'
                sm = f'SUMIFS({rng("COSTI",col)},{cE},{E},{cP},{P},{cA},"PAESE",{cI},"SI",{cV},"EUR")'
            return cnt, sm
        ci_n, ci_s = cost("ITALIA","tmin"); cp_n, cp_s = cost("PAESE","tmin")
        out["c_it"] = f'=IF({E}="","",IF({ci_n}=0,"",{ci_s}))'
        out["c_pa"] = f'=IF({E}="","",IF({cp_n}=0,"",{cp_s}))'
        cI_ = f'{L("CONFRONTO","c_it")}{r}'; cP_ = f'{L("CONFRONTO","c_pa")}{r}'
        out["t_min"] = f'=IF({E}="","",IF(AND({cI_}="",{cP_}=""),"",SUM({cI_},{cP_})))'
        _, ci_x = cost("ITALIA","tmax"); _, cp_x = cost("PAESE","tmax")
        out["t_max"] = f'=IF({E}="","",IF({L("CONFRONTO","t_min")}{r}="","",{ci_x}+{cp_x}))'
        tq = rng("COSTI","tipo")
        out["nq"] = (f'=IF({E}="","",IF(COUNTIFS({cE},{E})=0,"",COUNTIFS({cE},{E},{cA},"ITALIA",{tq},"NON QUANTIFICATO")'
                     f'+COUNTIFS({cE},{E},{cP},{P},{cA},"PAESE",{tq},"NON QUANTIFICATO")))')
        out["npost"] = f'=IF({E}="","",IF({ep("n_post")}="","",{ep("n_post")}))'
        out["sito"] = txt(f'IFERROR(INDEX({rng("ENTI","sito")},MATCH({E},{rng("ENTI","id")},0))&"","")')
        out["ver"] = txt(f'COUNTIFS({cE},{E},{cP},{P},{rng("COSTI","stato")},"DA VERIFICARE")'
                         f'+({ep("stato")}="DA VERIFICARE")'
                         f'+(IFERROR(INDEX({rng("PAESI","stato")},MATCH({P},{rng("PAESI","id")},0)),"")="DA VERIFICARE")')
        out["ultimo"] = txt(f'IF({ep("ultimo")}="","",{ep("ultimo")})')
    return out



STATO_SHEET = "STATO"
STATO_LABELS = [
    "Ultimo aggiornamento automatico (UTC)",
    "Esito dell'ultimo aggiornamento",
    "Enti nell'Albo CAI",
    "Paesi",
    "Coppie ente x Paese",
    "Periodo delle statistiche CAI",
    "Righe DA VERIFICARE (CAI)",
    "Modifiche rilevate nell'ultimo aggiornamento",
    "Ultimo aggiornamento schede Paese CAI (UTC)",
]

def col_index(sheet, key):
    """Indice 1-based della colonna `key` nel foglio `sheet`."""
    return [c["k"] for c in SHEETS[sheet]["cols"]].index(key) + 1

def col_type(sheet, key):
    c = [c for c in SHEETS[sheet]["cols"] if c["k"] == key][0]
    if c["nf"] == DATE or (c["nf"] and "yy" in c["nf"]): return "date"
    if c["nf"] in (EUR, NUM, "0"): return "number"
    return "text"
