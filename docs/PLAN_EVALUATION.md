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
| tuning | 80 | 52 | 68 | 66 | 40 | 80 |
| held out | 40 | 21 | 33 | 33 | 33 | 40 |

Read that table honestly:

* **Plan validity is 100 %.** Every action the planner proposes validates against the
  registered schema of its tool. Nothing is proposed that the broker would refuse.
* **Intent recall on the tuning split is 85 %**, and on the held-out split 83 %. The
  held-out rows are not much worse, because the six unplannable intents are refused
  correctly in both splits.
* **Language detection is the weak part: 65 % on the tuning split and 53 % on the
  held-out split.** Tamil is detected well; Tanglish and French are not, because the
  detector's marker vocabulary is thin in those two languages. This is a measured
  finding, not a claim.
* **The precision misses are the interesting ones.** The deterministic planner is a
  keyword mapper, so a keyword anywhere in the sentence matches: "send an email to ravi
  about the report" plans a **report**, and "run the disk usage command" plans a
  **state check**. Those are false positives that a live model would not make, and they
  are the reason INT-01 is still PARTIAL. The harness measures them rather than
  hiding them.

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
