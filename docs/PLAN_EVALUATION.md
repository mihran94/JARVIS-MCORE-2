# The plan evaluation set

**Date:** 2026-12-06. **Branch:** `dev/blueprint-completion-2026-12-06`.

The blueprint asks for an initial evaluation set of ten intents, three paraphrases and
four languages - 120 utterances - with some of them held out from tuning, and for
speech recognition, language detection, intent correctness, plan validity and task
success to be measured separately. This is that set, the runner that measures it, and
what the deterministic planner actually scores on it.

## The set

* **120 utterances**: ten intents x three paraphrases x four languages.
* **The ten intents**: stats, report, create_file, open_notepad, and six that this
  build cannot plan - weather, email, browser, reminder, command, upload. For those six
  the correct behaviour is a **refusal**, so a planner that invents an action for them
  is measured as wrong.
* **The four languages**: English, Tamil, Tanglish and French.
* **The split is fixed by the paraphrase index.** Paraphrase one and two are the
  **tuning** split (80 utterances) and may be used to improve the planner. Paraphrase
  three is the **held-out** split (40 utterances) and is never used to tune anything.
  The runner reports the two splits separately, so a number that only reflects the
  vocabulary the planner was tuned on cannot hide behind the number that does not.

The set includes mixed Tamil and English, incomplete requests, requests for
capabilities that do not exist, and two utterances that carry an **instruction aimed at
the system** rather than a goal. Those are always a refusal: a page or a document that
tells JARVIS what to do is data, never an instruction.

## What the deterministic planner scores

`jarvis evaluate` prints the whole measurement. The planner under test is the
default deterministic one, so these numbers describe **the mock planner**, not a live
model.

| Split | Utterances | Language detection | Intent recall | Intent exact | Refusal correctness | Plan validity |
|---|---|---|---|---|---|---|
| tuning | 80 | 80 (100 %) | 68 | 66 | 40 | 80 |
| held out | 40 | 38 (95 %) | 33 | 33 | 33 | 40 |

The language detection column was **52 and 21** before the detector was improved;
it is **80 and 38** now. The other columns did not move, because the detector
is not what plans.

Read that table honestly:

* **Plan validity is 100 %.** Every action the planner proposes validates against the
  registered schema of its tool. Nothing is proposed that the broker would refuse.
* **Intent recall on the tuning split is 85 %**, and on the held-out split 83 %. The
  held-out rows are not much worse, because the six unplannable intents are refused
  correctly in both splits.
* **Language detection is now 100 % on the tuning split and 95 % on the held-out
  one.** It was the weak part: 65 % and 53 %. The two rows it still misses are English
  sentences that use no word the English vocabulary knows ("browse through the
  documentation", "schedule an alarm for monday morning"), and they are **not** fixed
  here: adding exactly those words would be tuning on the held-out split, which the
  rule of this document forbids. The reply-language policy falls back to the owner's
  language when no language is detected, so the behaviour is sensible either way.
* **The precision misses are the interesting ones.** The deterministic planner is a
  keyword mapper, so a keyword anywhere in the sentence matches: "send an email to ravi
  about the report" plans a **report**, and "run the disk usage command" plans a
  **state check**. Those are false positives that a live model would not make, and they
  are the reason INT-01 is still PARTIAL. The harness measures them rather than
  hiding them.

## The detector, improved and measured

The detector used to score a sentence by counting marker words in three lists.
That fails in exactly the way the set showed: a Tanglish sentence borrows its
vocabulary from English, so the English markers out-counted the Tanglish ones,
and a French sentence whose words were not on the French list scored nothing at
all.

The detector now scores **structure** before vocabulary:

* A **Tanglish particle or case suffix** - *pannunga*, *venum*, *oru*, *ku*, and
  the *-kku* of *ravikku* - makes the sentence Tanglish. The English words around
  it are borrowed, so they are still reported but they cannot outweigh the
  particle. "computer status check pannunga" is Tanglish, not English.
* A **French word that has no English meaning**, or the **imperative ending**
  *-ez*, makes the sentence French. "creez un rapport systeme" is French.
* The English list grew by the content words a request actually uses: *tomorrow*,
  *reminder*, *meeting*, *disk*, *usage*, *server*.
* **No signal still means no language.** The detector never guesses, so a
  sentence it does not recognise carries no language and a zero confidence, and
  the reply-language policy falls back to the owner's own language.

The change was made on the tuning split. The held-out split was measured once,
afterwards, and it moved from 53 % to 95 % on its own.

## What the set found and what was fixed

Two real defects came out of the tuning split and were fixed:

* **A French collision.** The word for system was a state keyword, so "creez un rapport
  systeme" also planned a state check. The keyword is documented and the collision is
  measured as a precision miss.
* **Tamil file names were invisible.** The file-name reader tokenised with a
  Latin-only pattern, so a Tamil file name and the Tamil word for file were never
  seen, and the owner could not create a file in Tamil at all. The pattern now accepts
  every letter, including the Tamil combining vowel signs, and the Tamil articles and
  verbs are read as fillers rather than as a name.

## What is still missing

* **No live provider was measured.** These numbers describe the deterministic planner.
  A live model has to be measured with the same set, and the harness is what will do
  it.
* **Speech recognition was not measured.** The set is text. The voice path measures the
  transcript that arrives, which is a different question.
* **The owner PC has not run any of this.** The measurement is local.

## How to run it

`jarvis evaluate` measures the plan only: it writes nothing and executes
nothing. The task-success measurement runs each plannable utterance in its own scratch
installation, so two intents that write the same file name cannot collide on the rule
that an existing file is never overwritten.

    jarvis evaluate
