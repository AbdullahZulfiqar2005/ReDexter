#set document(title: "ReDexter | A controlled study of Android bytecode edits", author: "ReDexter")
#set page(paper: "a4", margin: (x: 19mm, top: 20mm, bottom: 19mm),
  header: [#text(size:9pt, fill:rgb("087467"),weight:"bold")[REDEXTER   /   RESEARCH PROPOSAL] #h(1fr) #text(size:9pt)[02 JAN 2027]],
  footer: [#text(size:8pt,fill:rgb("465a6a"))[Undergraduate research discussion   •   Phase 18] #h(1fr) #context {counter(page).display()} / 2])
#let ink = rgb("14344a")
#let sea = rgb("087467")
#set text(font:"Libertinus Serif",size:13pt,fill:ink)
#set par(leading:.65em)
#let title(t) = block(below:8pt)[#text(size:24pt,weight:"bold")[#t]]
#let sub(t) = block(above:15pt,below:4pt)[#text(size:14pt,fill:sea,weight:"bold")[#t]]
#let note(t) = block(width:100%,fill:rgb("e4f4ef"),inset:10pt,radius:5pt)[#t]
#title[Editing Android bytecode when only part of a method is understood]
#note[*Question*   Can a restricted, readable view help developers make a specified change while preserving unrelated Smali bytes and passing observable behavior checks?]

#sub[Why this problem matters]
A developer maintaining an authorized APK may need one label or calculation changed. A Java view can help locate the code, yet rebuilding the entire project introduces unrelated dependencies. Direct Smali editing is precise but requires familiarity with registers and instruction encodings. We want to measure when a narrower editor helps.

#sub[What ReDexter does]
RSmali displays verified statements, approximate projections and raw instructions together. The compiler retains the original Smali. It checks proposed edits against those bytes, applies only supported changes and renders the result again. Verification then separates source preservation from assembly, signing and behavior.
#align(center)[#image("architecture.svg",width:98%)]
#sub[One worked example]
In an owned fixture, we replaced #raw("result = a + b") with #raw("result = b * 3") and inserted #raw("result = result + a") before the return. The resulting DEX disassembled to the expected operations. For inputs 4 and 5 the predicted result changes from 9 to 19. That prediction still needs a runtime observation.

#sub[Where the contribution might lie]
Dexpler already lifts Dalvik code. apkSpy and DexPatcher support selective editing. The proposed contribution is an empirical account of the trade-off between accepting more edits and preserving the rest of a partially understood program. A paired comparison could also find that direct Smali editing works just as well.
#pagebreak()
#title[What the evidence supports]
#sub[Separate experiments, separate outcomes]
#set table(inset:7pt,stroke:none,fill:(x,y)=>if y==0 {ink} else if calc.odd(y) {rgb("edf3f6")} else {white})
#table(columns:(27%,73%),
  table.header(text(fill:white,weight:"bold")[Experiment],text(fill:white,weight:"bold")[Observation]),
  [25-app build trial], [21 signed requested edits. One app passed strict checks with all controls. No device tests in this cohort.],
  [Direct rebuilds], [Across 24 of those apps the direct assembler path omitted 532 field initializers. The differences also occurred without the editor.],
  [Five-app pilot], [All five untouched rebuilds passed strict comparison after a runner repair. Only one app had a qualifying string. Its edit passed and a wrong edit was detected.],
  [Arithmetic reach], [None of 120 methods under matching package paths qualified for the new arithmetic rule. A successful fixture does not establish real-app coverage.])
#sub[Proposed paired evaluation]
*1. Freeze tasks.* Choose new authorized app families before inspecting generated views. Define one observable change, an unchanged feature, a restart check and an intentionally wrong result. Retain missing and rejected cases.

*2. Compare workflows.* Give direct Smali plus JADX and RSmali the same originals, time limits and assembly tools. Run the original, packaging control, direct rebuild, untouched RSmali export and requested variants on disposable devices.

*3. Score independently.* Count app families with a verified requested change, matching control behavior and exact out-of-scope Smali bytes. Report strict disassembly separately. Track time and correctness in a counterbalanced participant study only after appropriate institutional review.

#note[*Request for supervision*   Help choose the primary endpoint, review the comparison and advise on device access and the approval process for participant research.]

#sub[Selected references and evidence]
#text(size:11pt)[Bartel et al. (2012), #link("https://arxiv.org/abs/1205.3576")[Dexpler]. Arnatovich et al. (2018), #link("https://doi.org/10.1109/ACCESS.2018.2808340")[Android behavior comparison]. Mauthe et al. (2021), #link("https://www.ida.liu.se/~ulfka17/papers/SANER2021.pdf")[Android app decompilation]. See the #link("https://github.com/AbdullahZulfiqar2005/ReDexter/tree/main/docs/research")[project research guide] for protocols, limitations and original results.]
