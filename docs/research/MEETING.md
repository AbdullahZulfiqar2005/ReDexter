# Supervisor meeting kit

## Who to approach

Start with **Dr Muhammad Arif Butt**. His [FCIT faculty listing](https://pucit.edu.pk/faculty-fcit/) includes operating systems, embedded systems and OS security. His [assembly course](https://pucit.edu.pk/computer-organization-and-assembly-language-programming/) is relevant to the bytecode discussion. Ask him to critique the preservation argument and recommend a program-analysis collaborator if needed.

The [faculty directory](https://pucit.edu.pk/faculty-fcit/) lists **Dr Muhammad Shahid Farid** with interests in algorithms, computer vision and image processing. A [society page](https://pucit.edu.pk/computer-society/) uses the spelling Shahid Fareed. Confirm which person you mean before addressing a message. If you mean Dr Farid, ask for an independent critique of sampling, measurement and algorithmic trade-offs. These recommendations reflect public interests. Availability and supervision preferences are unknown.

Keep leading the implementation yourself. Invite a faculty member to help design the experiment early. Discuss expected work, meeting cadence, contributions and authorship before committing to a paper. An introduction alone should not determine authorship.

## Suggested message

**Subject** — Request for a research meeting on Android bytecode editing

Dear Dr Butt,

I am developing ReDexter, a tool for making small, checked changes to Android bytecode. I would appreciate 20 minutes to discuss whether the evaluation is suitable for an undergraduate research paper.

In a five-app pilot, all untouched rebuilds passed strict comparison, but only one application met our predefined string selection rule. I want to compare the tool with direct Smali editing and test whether the requested behavior survives a rebuild.

I have a short demonstration and a two-page proposal. Would you be available to discuss the research question, comparison methods and possible supervision?

Regards,\
Abdullah

## Twenty-minute agenda

| Minutes | What to show |
|---|---|
| 0–3 | [Proposal](PROPOSAL.pdf) and the problem of a small change inside an incompletely understood method |
| 3–7 | Run the offline demo, then show the separate [Phase 16 worked example](../rsmali/README.md#phase-16--editing-arithmetic-in-a-verified-method). |
| 7–11 | Compare [Phase 8](../../benchmarks/phase8/RESULTS.md) with the [direct assembler control](../../benchmarks/phase9/RESULTS.md). Explain why the outcomes differ. |
| 11–16 | Show [Phase 17](../../benchmarks/phase17/README.md). Discuss the four missing targets and zero qualifying arithmetic methods. |
| 16–20 | Agree on one claim, one comparison, device access and the next review date. |

From the checkout root, the following demo needs only Python. It shows a no-op and a changed instruction. Keep private app workspaces closed during the meeting.

```sh
python3 -m redexter.rsmali demo
```

## Questions worth resolving

1. Is the strongest paper about partial editing, failure attribution, or an empirical comparison?
2. Which publication or competing tool would most challenge the contribution?
3. Should resource-only targets count against end-to-end reach, and how should we report the conditional DEX-only result?
4. Can the lab provide a disposable emulator or device and an independent reviewer for expected outputs?
5. What approval, consent and data-retention procedures are needed before a participant study?
6. What evidence would justify submitting a tool paper without a human-readability claim?
