# Lo stesso flusso con LangGraph

File `bolle/grafo.py`. I passi: legge ogni documento, controlla la lettura, confronta, salva la pratica,
**si ferma e aspetta una persona**, riprende con approva o rifiuta. Lettura, confronto e mail sono il codice di prima, riusato.

```
pip install -r requirements-langgraph.txt
python -m bolle.grafo avvia dati/pratiche/05-prezzo-cambiato
python -m bolle.grafo decidi ID approva --chi "Nome"
```

**Cosa aggiunge davvero**
- Se il programma si chiude a metà lettura, riparte e rilegge solo i documenti che mancano. Prima si ricominciava da capo.
- La pausa è un passo del flusso: si può aggiungere un passo dopo l'approvazione senza inventare un altro modo di aspettare.
- Si può chiedere a che punto è una pratica, anche se si è interrotta.

**Cosa non aggiunge**
- Non legge meglio e non trova più errori: stesso modello, stesse regole, stessi risultati sulle 12 pratiche.
- L'attesa della persona c'era già: la pratica restava salvata in SQLite. Per tre documenti il codice di prima basta ed è più corto.
- Non è un agente: l'ordine dei passi è fisso, il modello non sceglie niente.

**Prove (22/12/2026), sulle risposte registrate, senza chiamare un modello**: 21 test nuovi su 21, più i 66 di prima.
Il processo viene ucciso davvero in tre punti (durante la lettura, dopo aver scritto la pratica, dopo aver scritto la decisione)
e poi ripreso: nessun documento già salvato viene riletto, nessuna pratica o decisione doppia.

**Limiti**: il flusso si usa da riga di comando, la pagina web e n8n usano ancora la versione di prima. Una decisione presa
dalla pagina web non fa avanzare il grafo; se poi si decide anche dal grafo, resta valida la prima. Manca "correggi la mail".
Lo stato è in un file SQLite su un solo computer, e contiene il testo dei documenti in chiaro. Cancellando la pratica dalla pagina
se ne va anche da lì; un flusso interrotto prima di arrivare in archivio invece resta, finché non si cancella il file. Due programmi che riprendono
insieme la stessa pratica non sono stati provati.

## Domande tecniche

1. **Perché LangGraph e non codice normale?** Per tre documenti il codice normale basta. LangGraph serve quando il flusso si
   ferma ad aspettare qualcuno o può interrompersi: salva ogni passo e riparte da lì.
2. **Come si ferma e come riparte?** Un passo chiama `interrupt`: lo stato va su disco e il programma si può chiudere.
   Per ripartire si passa la decisione con `Command(resume=...)` e lo stesso numero di pratica (`thread_id`).
3. **Se cade a metà, rischi di fare una cosa due volte?** Sì, perché il passo interrotto riparte dall'inizio. Per questo i due
   passi che scrivono controllano prima se hanno già scritto. L'ho provato uccidendo il programma proprio lì.
4. **Dov'è l'intelligenza artificiale?** Solo nella lettura dei documenti. Conti, confronto e mail li fa codice normale.
   Ogni valore letto viene cercato nel testo; se non c'è, resta fuori dai conti e lo vede la persona.
5. **Cosa cambieresti per usarlo in un'azienda?** Lo stato su PostgreSQL invece che su SQLite, accessi con password, la pagina web
   collegata al grafo, e una prova su documenti veri del cliente.
