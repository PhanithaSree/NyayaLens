# Evaluation questions

**Status: approved by the project owner on 2026-12-27 and frozen.** They are not changed to improve the scores.

**Review so far:** The project owner read all questions in Claude's summary. A second AI assistant checked questions 1, 8, 9, 12 and 14 against the judgment texts. The project owner compared questions 1, 2 and 4 with the PDFs on 28 December 2026, before the run of the current version. The other 13 questions with an answer were not compared with the PDFs, and no lawyer has checked any of them.

20 questions: 6 in everyday words, 5 with section numbers, 5 about a specific case, and 4 that our 50 judgments cannot answer. The program reads `backend/evaluation/questions.json`; this file shows the same content.

- **What counts as correct:** a paragraph where the court itself answers the question or a main part of it. Facts, arguments of the parties, summaries before the judgment and the bare text of a law do not count.
- **How they were found:** by Claude, who also built the search: the top 10 of semantic search and of BM25, mixed without showing which search found what, plus a separate keyword check of all 50 judgments.
- **Long paragraphs:** the search finds pieces. Where a paragraph has several pieces, only those that contain the answer count.
- **Paragraph:** the printed number, only if the Validator found no problem with it.
- **Recall@5** is the share of the correct paragraphs found in the first 5 results, **Hit@5** asks for at least one, and **MRR** is 1 divided by the place of the first correct result (0 if it is not in the first 5).
- **Question 9** has 8 correct paragraphs, so its Recall@5 cannot reach 100%.
- **Question 12** counts the majority view only. A separate opinion partly disagrees (PDF page 146).
- **Question 4:** the judgment also describes a state rule that said the opposite (PDF page 10). The court struck it down.

## Questions with an answer

### 1. My brother fell from a moving train and died, but no ticket was found on him. Can the railway refuse to pay us compensation?

*Type: everyday words.* **Short answer:** No, not only because the ticket is missing.

**Judgment:** DOLI RANI SAHA v. UNION OF INDIA ([2024] 8 S.C.R. 391)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 6–7 (words on 7) | 13 | “…mere absence of a ticket would not negate the claim that the deceased was a bona fide passenger…” | States the rule, relying on Rina Devi, and that the burden then moves to the railway |
| 7 | 14 | “…The burden of proof then shifted to the Railways, which has not discharged its burden…” | Applies the rule to this family |

### 2. Can the police lock up or take over someone's house or land while they investigate a crime?

*Type: everyday words.* **Short answer:** No. Section 102 of the Criminal Procedure Code covers movable property only.

**Judgment:** NEVADA PROPERTIES PRIVATE LIMITED THROUGH ITS DIRECTOR v. STATE OF MAHARASHTRA AND ANR. ([2019] 15 S.C.R. 223)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 28 | 18 | “…would not include immovable property…” | States the answer in one sentence |
| 28–30 (words on 29) | 20 | “…does not support the interpretation that the police officer has the power to dispossess a person in occupation…” | Gives the reasons |
| 30 | 21 | “…would not include the power to attach, seize and seal an immovable property…” | The final answer of the court |

### 3. A woman was sexually harassed at work and complained many months later. Does losing her position afterwards give her more time to complain?

*Type: everyday words.* **Short answer:** No, unless the later action is directly linked to the harassment. Here it was not.

**Judgment:** VANEETA PATNAIK v. NIRMAL KANTI CHAKRABARTI & ORS. ([2025] 10 S.C.R. 253)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 8 | 24 | “…cannot be attributed as an act of sexual harassment in connection with the previous incidents…” | Says the removal was not harassment |
| 8 | 26 | “…fall short of being actions amounting to acts of sexual harassment…” | Same point for all actions of August 2023 |
| 8–9 (words on 9) | 27 | “…there has to be a direct link between the action complained of and an overt act of sexual harassment…” | States the test |
| 9 | 29 | “…the incident of April 2023, remains the last event related to sexual harassment…” | Says from which event the time is counted |

### 4. Can a registration office refuse to register a property sale because the seller has not proved that he owns it?

*Type: everyday words.* **Short answer:** No. The office does not decide who owns the property.

**Judgment:** K. GOPI v. THE SUB-REGISTRAR & ORS. ([2025] 5 S.C.R. 47)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 8 | 9 | “…on the ground of failure to produce documents of title of the vendor, registration could not have been refused…” | Applies the rule to this sale |
| 9 | 11 | “…No provision under the 1908 Act confers power on any authority to refuse registration of a transfer document…” | Says that the Act gives no such power |
| 10–11 (words on 10) | 15 | “…He has no adjudicatory power to decide whether the executant has any title…” | States the rule in full |

### 5. A wife dies violently at home, only her husband was there, and his story turns out to be false. What may the court conclude from that?

*Type: everyday words.* **Short answer:** A false explanation is a strong circumstance against him.

**Judgment:** WAZIR KHAN v. STATE OF UTTARAKHAND ([2023] 11 S.C.R. 39)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 8 | 23 | “…offers an explanation which is found to be untrue, then the same becomes an additional link in the chain of circumstances…” | The general rule |
| 8 | 24 | “…The same can be counted as providing a missing link…” | Applies it to this husband |
| 8–9 (words on 9) | 25 | “…it is a strong circumstance which indicates that he is responsible for commission of the crime…” | The rule for a wife killed at home: the closest match |

### 6. Can a Muslim father divide his property among his children while he is still alive?

*Type: everyday words.* **Short answer:** Not by partition. He can give it away as a gift (hiba).

**Judgment:** MANSOOR SAHEB (DEAD) & ORS. v. SALIMA (D) BY LRS. & ORS. ([2024] 12 S.C.R. 923)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 13–14 (words on 13) | 19 | “…division of property is only possible upon the death of a person…” | Reads this from the religious sources |
| 14 | 20 | “…partition while a person is alive between him and his heirs is impermissible…” | States the answer in one sentence |
| 14 | 21 | “…would have been through hiba…” | Applies the rule and names the permitted way |

### 7. How much of what an accused person tells the police can be used as evidence under section 27 of the Evidence Act?

*Type: section number.* **Short answer:** Only the part that directly led to the discovery of a fact.

**Judgment:** VENKATESH @ CHANDRA & ANR. ETC v. STATE OF KARNATAKA ([2022] 4 S.C.R. 556)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 22–24 (words on 24) | 18 | “…only that part of the statement which leads to the discovery of certain facts alone could be marked in evidence…” | Explains the section with the knife example. Long paragraph, 3 pages **(only 2 of its 3 pieces count)** |
| 24 | 19 | “…rather than only that part of the statement which leads to the discovery of facts…” | Criticises recording the whole statement |

### 8. If someone admits signing a cheque that bounced, who has to prove whether there was a debt under sections 138 and 139?

*Type: section number.* **Short answer:** The person who signed. The law presumes a debt until they show otherwise.

**Judgment:** M/S S.S. PRODUCTION AND ANR. P1: M/S S. S. PRODUCTION P2: TR. S. SUBBIAH v. TR. PAVITHRAN PRASANTH ([2024] 10 S.C.R. 2248)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 6–8 (words on 6) | 8 | “…would not shift the onus on the complainant…” | A defence needs evidence, not only a statement **(only 1 of its 2 pieces count)** |
| 8–13 (words on 10) | 12 | “…mere admission of the drawer’s signature, without admitting the execution of the entire contents in the cheque, is now sufficient to trigger the presumption…” | Explains the presumption fully, relying on Rajesh Jain. Very long paragraph, 6 pages **(only 2 of its 6 pieces count)** |

### 9. Can a pollution control board make a company pay for environmental damage under section 33A of the Water Act?

*Type: section number.* **Short answer:** Yes, to repair or prevent damage, not as a punishment. But the power can be enforced only after the principles and procedure, including basic natural justice, are set out in subordinate legislation (rules and regulations).

**Judgment:** DELHI POLLUTION CONTROL COMMITTEE v. LODHI PROPERTY CO. LTD. ETC. ([2025] 8 S.C.R. 362)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 8 | number not verified | “…can impose and collect restitutionary or compensatory damages…” | Summary at the start of the judgment |
| 27–28 (words on 28) | 27 | “…The Boards are empowered to take similar actions under Sections 33A and 31A of the Acts…” | List of the legal position |
| 28 | 28 | “…these regulators in exercise of these powers can impose and collect…” | States the answer |
| 28–29 (words on 28) | 29 | “…for the payment of costs for the same…” | Says that section 33A gives this power |
| 29 | number not verified | “…State Board cannot impose environmental damages in case of every contravention…” | The limit of the power |
| 32 | 37 | “…can impose and collect as restitutionary and compensatory damages fixed sums of monies…” | Repeats the answer at the end |
| 31–32 (words on 31) | 35 | “…necessary subordinate legislation in the form of rules and regulations must be notified…” | The condition: rules must come first |
| 33 | 39 | “…shall be enforced only after detailing the principle and procedure…” | The final order: (b) gives the power, (c) the condition |

### 10. How long does a party have to ask the court to appoint an arbitrator under section 11, and from when does the time run?

*Type: section number.* **Short answer:** Three years, from the failure or refusal to appoint the arbitrator.

**Judgment:** BHARAT SANCHAR NIGAM LTD. & ANR. v. M/S NORTEL NETWORKS INDIA PVT. LTD. ([2021] 2 S.C.R. 644)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 14 | 11 | “…would arise upon the failure to make the appointment of the arbitrator within a period of 30 days…” | Says when the time starts |
| 17 | 15 | “…is 3 years’ from the date of refusal to appoint the arbitrator, or on expiry of 30 days’, whichever is earlier…” | Gives both parts in one sentence |
| 18 | 17 | “…provides a period of 3 years from the date when the right to apply accrues…” | Gives the period, and calls it too long |
| 18–19 (words on 18) | 18 | “…within the period of 3 years of rejection of the request…” | Applies both parts to this case |
| 33 | 40 | “…will begin to run from the date when there is failure to appoint the arbitrator…” | The final answer of the court |

### 11. Can the same facts be both criminal breach of trust (section 406 IPC) and cheating (section 420 IPC)?

*Type: section number.* **Short answer:** No. The two offences exclude each other.

**Judgment:** DELHI RACE CLUB (1940) LTD. & ORS. v. STATE OF UTTAR PRADESH & ANR. ([2024] 8 S.C.R. 670)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 23 | 27 | “…in the same breath it cannot be said that the accused has also committed the offence of cheating…” | States the answer |
| 25 | 30 | “…they are mutually exclusive and different in basic concept…” | Explains why |

### 12. In ONGC v. Afcons, could the arbitrators decide their own fees?

*Type: specific case.* **Short answer:** No, not alone and with binding effect.

**Judgment:** OIL AND NATURAL GAS CORPORATION LTD v. AFCONS GUNANUSA JV ([2022] 10 S.C.R. 660)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 91 | 99 | “…the arbitrators cannot be the judge of their own claim…” | Conclusion with the reason |
| 124–125 (words on 124) | 158 | “…Arbitrators do not have the power to unilaterally issue binding and enforceable orders determining their own fees…” | The final answer of the majority **(only 1 of its 2 pieces count)** |

### 13. In Vinay Sharma v. Union of India, on what grounds could the court examine the rejection of a mercy petition?

*Type: specific case.* **Short answer:** Only a few, such as no application of mind, irrelevant reasons, missing material or arbitrariness.

**Judgment:** VINAY SHARMA v. UNION OF INDIA AND OTHERS ([2020] 10 S.C.R. 393)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 8 | 12 | “…their orders can be impugned on the following grounds…” | Lists five grounds, quoted from Epuru Sudhakar |
| 10 | 16 | “…the scope is very limited and the Court is called upon to examine…” | Lists the grounds for this case |

### 14. In the Skill Lotto case, why could GST be charged on lottery tickets?

*Type: specific case.* **Short answer:** A lottery ticket is an “actionable claim”, and the GST Act may count that as goods.

**Judgment:** SKILL LOTTO SOLUTIONS PVT. LTD. v. UNION OF INDIA & ORS. ([2020] 13 S.C.R. 151)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 32 | 48 | “…The Constitution Bench in Sunrise Associates has categorically held that lottery is actionable claim…” | Joins both steps: lottery is an actionable claim, and the Act counts that as goods |
| 32–33 (words on 33) | 49 | “…expansive definition of goods given in Section 2(52) cannot be said to be not in accord with the constitutional provisions…” | Parliament may define goods this widely |
| 37 | 59 | “…actionable claims are goods…” | Rejects the objection |
| 37 | 61 | “…is neither illegal nor unconstitutional…” | The formal answer on the definition |
| 37 | 62 | “…lottery is an actionable claim as proposition of law…” | The formal answer on lottery |

### 15. Why was Pyare Lal v. State of Haryana sent to a larger bench?

*Type: specific case.* **Short answer:** An earlier five-judge decision might allow release under a general policy, without each case going to the Governor.

**Judgment:** PYARE LAL v. STATE OF HARYANA ([2020] 6 S.C.R. 249)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 22 | 14 | “…was rendered by the Constitution Bench of this Court…” | Gives the reason |
| 22–23 (words on 22) | 15 | “…Whether in exercise of power conferred under Article 161 of the Constitution a policy can be framed…” | The question sent to the larger bench |

### 16. In Tarun Dhameja v. Sunil Dhameja, did the word "optional" mean that there was no binding agreement to arbitrate?

*Type: specific case.* **Short answer:** No. The clause was still binding and one partner could use it.

**Judgment:** TARUN DHAMEJA v. SUNIL DHAMEJA & ANR. ([2024] 12 S.C.R. 987)

| PDF page | Paragraph | Expected text, in short | Why it is correct |
|---|---|---|---|
| 3 | number not verified | “…it cannot be said that the arbitration clause is optional in the sense that the arbitration clause is non-existent…” | States the answer |
| 5–6 (words on 6) | number not verified | “…This does not obliterate or write off the arbitration clause…” | Explains how to read the word |

## Questions our 50 judgments cannot answer

Not part of Recall@5 and MRR. They test “not enough evidence” later.

| No. | Question | Why it cannot be answered |
|---|---|---|
| 17 | A surgeon left an instrument inside a patient. How do courts decide whether this was medical negligence? | No judgment discusses the negligence of a doctor. Only injuries in criminal cases appear |
| 18 | Can a wife who earns a salary still claim monthly maintenance from her husband under section 125 of the CrPC? | Section 125 appears only in the Railways Act; the CrPC appears only on other points. Tests whether a matching number misleads the search |
| 19 | What did the Supreme Court decide about section 66A of the IT Act in Shreya Singhal v. Union of India? | This judgment is not among our 50, and no paragraph names it. The model may know it from training, so this tests whether it stays with our sources |
| 20 | After a divorce, how does a court decide which parent the child should live with? | One paragraph only lists “custody” as a topic of personal law; none decides it |
