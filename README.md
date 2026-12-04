# 🍕 JustEat MCP
__Una storia di noia, vibecoding, fame e pigrizia__ 

[![PyPI](https://img.shields.io/pypi/v/justeat-mcp)](https://pypi.org/project/justeat-mcp/)
[![Downloads](https://img.shields.io/pypi/dm/justeat-mcp)](https://pypi.org/project/justeat-mcp/)
[![GitHub Stars](https://img.shields.io/github/stars/Mike3285/justeat-mcp)](https://github.com/Mike3285/justeat-mcp)
[![Python](https://img.shields.io/pypi/pyversions/justeat-mcp)](https://pypi.org/project/justeat-mcp/)

JustEat MCP permette di cercare ristoranti, consultare menu e preparare il carrello di Just Eat Italia direttamente da
un assistente AI compatibile con MCP, come Codex. Tutto senza muoverti dal divano.

Perché interrompere il lavoro per perderti tra menu ricchi di foto di patatine fatte con l'AI e indecisione?
Apri un altra tab, fatti consigliare dall'agente qualcosa e ordinalo, senza intaccare la tua produttività!


Funziona sul tuo computer, senza server esterni. 

Se arrivo a 100 stellette lo metto anche sui marketplace!

**La conferma dell'ordine è volutamente esclusa dalle funzionalità**

Il bot vi preparerà l'ordine con ristoranti e cibi da voi scelti, e vi aprirà il broswer direttamente sulla pagina di
riepilogo dell'ordine, pronto per essere confermato manualmente e inviato.

**L'assistente NON può inviare ordini autonomamente**

## 🦥 INSTALLAZIONE ULTRA PIGRA

Non hai voglia di leggere le istruzioni o di eseguire comandi da terminale? Fai lavorare il tuo agente!

Copia e incolla questo prompt dentro il tuo agente AI, premi Invio, lascialo macinare e riavvialo quando ha finito, in modo che carichi il nuovo MCP.

```text
Installa e configura il seguente server MCP sul mio computer:

https://github.com/Mike3285/justeat-mcp

Occupati autonomamente dell'intera installazione:

- Leggi il README e analizza la struttura del repository.
- Verifica la presenza dei prerequisiti e installa quelli mancanti.
- Clona il repository in una directory appropriata.
- Installa tutte le dipendenze necessarie.
- Configura il server MCP nel client AI che sto utilizzando.
- Preserva tutte le configurazioni e gli altri MCP già installati.

Configura inizialmente la modalità normale, senza autenticazione.
Non chiedermi credenziali o cookie di Just Eat.

Risolvi autonomamente eventuali errori di installazione.
Al termine, comunicami l'esito e indicami se devo riavviare il client.
```

Una volta riavviato l'agente, prova a chiedergli:

> Ho fame, cosa posso ordinare nella mia zona?

Buon appetito! 🍕

## Installazione nei principali client MCP
### OpenAI Codex
codex mcp add justeat -- uvx justeat-mcp@latest

### Claude Code
claude mcp add --scope user --transport stdio justeat -- uvx justeat-mcp@latest

### VS Code
code --add-mcp '{"name":"justeat","type":"stdio","command":"uvx","args":["justeat-mcp@latest"]}'

### Claude Desktop, Cursor, LM Studio e altri client compatibili
{
  "mcpServers": {
    "justeat": {
      "command": "uvx",
      "args": ["justeat-mcp@latest"]
    }
  }
}

## 🚀 Installazione __"come ai vecchi tempi"__ (sorgente)

### Requisiti

- [Git](https://git-scm.com/)
- Python 3.11 o superiore
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- Un assistente compatibile con MCP, ad esempio [Codex](https://developers.openai.com/codex/)

Clona il repository e installa le dipendenze:

```bash
git clone https://github.com/Mike3285/justeat-mcp.git
cd justeat-mcp
uv sync
```

## Funzionalità

- Puoi discutere della cena con il tuo assistente AI
- Se la memoria è attiva, puoi dirgli "ordina il solito!" e sentirti simpatico
- Puoi fargli fare analisi e ricerche per trovare il kebab che costa meno della città
- Con i comandi vocali puoi di nuovo provare l'ebbrezza di dire a qualcuno cosa mangerai stasera
- Può scegliere direttamente che cosa farti mangiare stasera, per quando non hai voglia nemmeno di pensarci
- Perfetta integrazione per maggiordomi AI

## 🍔 Modalità normale — senza autenticazione

Non è necessario avere un account Just Eat per utilizzare le funzionalità di base:

- Cercare ristoranti per città e CAP.
- Scoprire nuovi ristoranti e tipi di cucina.
- Confrontare prezzi, valutazioni e tempi di consegna.
- Consultare menu, ingredienti e personalizzazioni.
- Preparare un carrello

L'assistente ti aprirà il browser e alla fine potrai autenticarti e pagare in autonomia

### Attivazione in Codex

Dalla cartella del progetto, esegui:

```bash
codex mcp add justeat-mcp -- uv --directory "$PWD" run justeat-mcp
```

Verifica che il server sia registrato:

```bash
codex mcp list
```

Avvia Codex:

```bash
codex
```

Digita `/mcp` per visualizzare gli strumenti disponibili.

### Prova a chiedere

- "Quali pizzerie sono aperte a Milano, CAP 20121?"
- "Vorrei mangiare sushi spendendo meno di 20 euro, dove lo ordino?"
- "Stasera kebabbino, dov'è il più vicino?"
- "Che cosa c'è di aperto a quest'ora?"

## Guest baskets

The first basket operation can start a guest session from an empty cookie file. Just Eat
issues a `je-auser` cookie, which the MCP saves privately for subsequent basket operations.
The delivery location comes from `activeAddress` or from the verified
`delivery_coordinates` passed to `add_to_cart` as `[latitude, longitude]`.

Use the browser handoff to review the same basket and continue through Just Eat's guest
checkout. The account checkout-options API requires a login, so guest handoff opens the
site for review directly.

## 🔧 Modalità avanzata — con autenticazione

Collegando il tuo account Just Eat, il browser potrà aprirsi già loggato, così potrai usare i tuoi metodi di pagamento
salvati per completare il tuo ordine

### 🔑 Autenticazione

Non è necessario effettuare il login dal browser ogni volta: puoi salvare i cookie della tua sessione Just Eat in un
file locale e riutilizzarli finché sono validi.

1. Accedi normalmente a Just Eat dal tuo browser e seleziona l'indirizzo di consegna.
2. Premi `F12` e apri la sezione **Archiviazione → Cookie** (Firefox) oppure **Application → Cookies** (Chrome).
3. Seleziona il dominio Just Eat e copia i valori dei cookie indicati nel file `.secrets/cookies.json`.
4. Apri il file e inserisci i valori corrispondenti.

Il file `.secrets/cookies.json` viene creato automaticamente al primo avvio, con i valori inizialmente vuoti.
Non devi crearlo manualmente. 

Inserisci i valori dei tuoi cookie tra le virgolette:

```json
{
  "je-at": "",
  "je-rt": "", 
  "je-auser": "",
  "activeAddress": ""
}
```

Salva il file e riavvia l'assistente. Per verificare la sessione, chiedi:

> Sono autenticato su Just Eat?

I cookie rimangono sul tuo computer. **Non condividerli, non inserirli nelle conversazioni con l'assistente e non
pubblicare il file su GitHub.**

Se la sessione scade e il rinnovo automatico non riesce, dovrai aggiornare i cookie.

### 🌐 Abilitare il browser per il checkout

Installa i componenti del browser Camoufox:

```bash
uv run python -m camoufox fetch
```

Se hai già registrato il MCP in modalità normale, aggiorna la configurazione:

```bash
codex mcp remove justeat-mcp

codex mcp add justeat-mcp \
  --env "JE_COOKIE_FILE=$PWD/.secrets/cookies.json" \
  --env JE_BROWSER_ENABLED=true \
  -- uv --directory "$PWD" run justeat-mcp
```

Riavvia Codex.

Ora puoi chiedere, ad esempio:

- «Aggiungi due Margherite con impasto normale al carrello.»
- «Aggiungi una Coca-Cola e rimuovi una pizza.»
- «Quanto costa l'ordine, consegna inclusa?»
- «Aprimi il riepilogo dell'ordine.»

L'apertura automatica del checkout è ancora sperimentale: se necessario, prosegui manualmente nella finestra del
browser.

**Conferma e pagamento devono sempre essere confermate dall'utente.**

## 🧩 Utilizzo come plugin desktop

Il repository include i manifest per i client desktop compatibili con Agent Plugins.

Puoi creare il pacchetto del plugin con:

```bash
python3 scripts/package_plugin.py
```

Per l'installazione tramite marketplace locale, consulta
la [guida ai plugin OpenAI](https://developers.openai.com/plugins/build/plugins).

Il server funziona localmente tramite stdio e non è direttamente utilizzabile da ChatGPT Web.

## 🔄 Aggiornamenti

Per aggiornare il progetto all'ultima versione, dalla cartella del progetto esegui:

```bash
git pull
uv sync
```

## ⚠️ Note

JustEat MCP è un progetto sperimentale, indipendente e non affiliato a Just Eat.

Il rinnovo automatico della sessione e il checkout non sono ancora completamente verificati.

Utilizza il progetto nel rispetto delle condizioni del servizio.
<!-- mcp-name: io.github.Mike3285/justeat-mcp -->
