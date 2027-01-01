# ReDexter ko khud samajhne ki guide

**Phase 18** — [Research guide](research/README.md) aur [do safhon ki proposal](research/PROPOSAL.pdf) tayyar hain. Paanch naye APKs baghair tabdeeli ke dobara ban gaye. Sirf aik mein hamaray rule ke mutabiq string mili aur woh badal gayi. In paanch ko Android par abhi chalaya nahi. [Phase 16](rsmali/README.md#phase-16--editing-arithmetic-in-a-verified-method) mein kuch seedhay integer methods mein naye hisaab ke steps bhi daal sakte hain.

## Abhi project kahan tak pohancha hai?

ReDexter ab Smali ko RSmali mein dikhata hai. Kuch numbers, strings aur operators badal sakte hain. Ab agar poora method samajh na aaye tab bhi us mein aik martaba aane wali string ko badalna kabhi mumkin hota hai. Baqi code waisa hi rehta hai. Agar method ki shuruat ya aakhir samajh na aaye to import ruk sakta hai.

- [Field Trip](rsmali/FIELD_TRIP.md) mein teen tabdeeliyon ke baad Android par 7 ki jagah 15 aaya.
- [River Ferry](../benchmarks/RESULTS.md) mein 9 mein se sirf 1 method readable tha. Baghair edit ke saare 9 methods mehfooz rahe. Ticket ki qeemat badal gayi, lekin 64-bit fee ko edit karna mumkin nahin tha.
- Ghalat qeemat wali app bhi khul gayi thi. Do taps aur restart ke baad totals check karne se ghalti pakri gayi.
- [Phase 2](../benchmarks/phase2/RESULTS.md) mein paanch asli apps ka Smali bilkul waisa hi wapas mila. Dobara build karke chaar apps ka Smali match hua. Clean Timer mein seedha Smali build karne par bhi wohi farq aaya. Paanch mein se koi maangi hui edit build nahin hui. Colab mein emulator nahin chala, is liye apps ka behavior abhi check karna baqi hai.

- [Phase 3](../benchmarks/phase3/RESULTS.md) mein paanch purani apps mein se teen ki string badal kar APK ban gayi. Chess Clock aur Page ne sakht check pass kiya. Clean Timer mein pehle wala farq raha. Nayi app Signboard mein method ka naam nahin mila. Android par chalana abhi baqi hai.

- [Phase 4](../benchmarks/phase4/README.md) mein ab purana method naam na milay to exact string aur us ke aas paas ka code dekh sakte hain. Heading Calculator aur Signboard mein aik aik mumkin jagah mili. PhoneFoneFun mein aik jaisi teen strings thin, is liye edit rok di. Is baar kisi APK ko badla nahin gaya.

- [Phase 5](../benchmarks/phase5/RESULTS.md) mein hum ne dekha ke string kis function ko di ja rahi hai. PhoneFoneFun mein teen khaali strings mein se sirf hang-up wali badli. Heading Calculator aur Signboard bhi edit ho kar build ho gaye. Teenon ka code check pass hua. Android par chala kar dekhna abhi baqi hai.

- [Phase 6 aur 7](../benchmarks/phase6/RESULTS.md) mein Android 11 par chhay apps ki maangi hui tabdeeliyan check ki gayin. Chhay ke chhay tests pass huay. Ghalat number wali app bhi pehchaan li. Clean Timer ka code dobara check karne par purana farq ab bhi hai. APKs ko nayi key se sign kiya tha. Yeh wohi apps hain jin par hum pehle kaam kar chukay hain, is liye nayi apps ki guarantee nahin hai.

## Purani Java pipeline ka record

Neeche wali guide pehle wale Java experiment ki hai. Naye editor ke liye [RSmali guide](rsmali/README.md) dekhein.


Yeh guide commit `cdd3675` ke 54 tracked files, teen local planning documents aur saved runs ko samjhati hai. Har tracked file ka naam clickable hai. Local folders fresh clone mein nahi aate. Code parhne ka asaan tareeqa hai ke pehle Counter ka button samjho, phir dekho usi button ka code APK se wapas laane mein kya toot gaya.

## Ek kahani mein poora project

Socho tumne LEGO ki gaari banayi. Gaari bach gayi, banane wali kitaab kho gayi. Tum nayi kitaab likhna chahte ho jisse koi aur waisi gaari bana sake. Ab teen sawal alag hain. Kya kitaab parhi ja sakti hai? Kya us se gaari ban sakti hai? Kya gaari chalti aur murti bhi pehle ki tarah hai?

Android mein gaari **APK** hai, kitaab **source project** aur dobara banana **build** hai. APK ke andar **DEX** mein Android ki instructions hain. **JADX** unhein Java mein likhne ki koshish karta hai. **Apktool** unhi instructions ko **Smali** mein dikhata hai aur tasveerein, XML waghera nikalta hai. Smali se compiled kaam ke clues milte hain. Kho gaye comments, asli variable names ya bilkul wahi source milne ki guarantee nahi.

ReDexter Python ka program hai jo terminal se chalta hai. Yeh in tools ko order mein chalata hai, kharab project ko rules se theek karta hai, aur zaroorat par AI ka diya hua chhota code change check karta hai. Maqsad apni ya ijazat wali purani Android app ka editable project banana aur uska kaam test karna hai. Filhaal Java par focus hai. Native C/C++, DRM, mushkil Kotlin aur bohat zyada badle hue naam pehli study se bahar rakhna behtar hai.

## Ek button ka safar

1. Original Counter mein Increment dabao. `MainActivity` apne `count` ko `CounterState.increment(count)` mein bhejti hai. Wahan 1 jama hota hai.
2. `persistAndRender()` number ko phone ki chhoti storage `SharedPreferences` mein likhta hai. `updateDisplay()` screen ka number badalta hai. App dobara khulne par `onCreate()` purana number parhta hai.
3. APK se Java banate waqt JADX ne button ke andar `this.f$0` likha. Generated Java mein is naam ka variable maujood hi nahi tha. Dono buttons par yahi ghalti thi. Compiler ne lines 31 aur 37 dikhayin.
4. Saved repair ne dono jagah `MainActivity.this` use kiya. Button ki baat sunne wala chhota object ab bahar wali screen ko sahi tarah bula sakta hai. Ek hi method `onCreate` mein do ghaltiyan theen, is liye ek patch kaafi tha.
5. Saved Gradle log mein APK ban gayi. Ab original aur rebuilt ko alag saaf emulator par chalao. Zero se do taps par 2, app band karke dobara kholne par 2, Reset par 0 aana chahiye. Doosre check mein app uninstall ya data clear mat karna. In teenon ke device results abhi pending hain.

## File atlas

### Project ki bunyaad

- [README.md](../README.md) GitHub ka pehla safha. Diagram, installation, commands aur preliminary results. Is ki example commands alag runs ki hain. Counter ka input khud banana hai aur converter ka v5 folder fresh clone mein nahi milta.
- [PROGRESS.md](legacy/PROGRESS.md) Experiment diary. Har phase mein kya bana aur kya atka. Neeche purane next steps bhi hain. Kisi claim ko specific run log se milao.
- [pyproject.toml](../pyproject.toml) Python 3.10+, Tree-sitter, Java grammar, development ke liye pytest aur package banane ki settings. Isi mein terminal ka `redexter` naam Python ke `cli.main` se jurta hai. Package description filhaal PROGRESS se aati hai.
- [.gitignore](../.gitignore) Git ko batati hai ke local tools, APK, runs, build output, private plans aur caches chhor de. Isi liye tumhari machine aur GitHub ki files alag dikhengi.
- [LICENSE](../LICENSE) ReDexter ka MIT license aur copyright notice. Har benchmark app ka apna license manifests mein alag likha hai.

**Local documents** Git mein nahi hain. `Smali_Guided_APK_Reconstruction_Blueprint.docx` bari vision, risks, 50–100 apps aur optional model training batata hai. 80–95% uska target tha. `Execution_Plan.docx` practical experiment hai jisme 5 practice apps aur 15 alag evaluation apps ka plan hai. `Execution_Plan.pdf` usi plan ki 9-page reading copy hai. Pehle dono plans ke kaam ka farq samjho. Calendar ko side par rakho.

### Python ka control room

- [redexter/__init__.py](../redexter/__init__.py) Package ka ta’aruf aur version 0.1.0. Yahan se Android build start nahi hoti.
- [redexter/cli.py](../redexter/cli.py) Darwaza. `build_parser` user ke options samajhta hai aur `main` sahi function chalata hai. `toolchain` versions, `extract` raw project, `stabilize` fixed copy, `align` matches, `export-requests` AI ke sawal, `apply-responses` jawab ki jaanch aur `verify` device check karte hain. Har command ko alag chalana padta hai.
- [redexter/config.py](../redexter/config.py) `Toolchain.discover` local tools, PATH aur Android SDK dhoondta hai. `RepairBudget` mein har method ke liye 3 tries, har app ke liye 12 proposals aur har condition ke liye 30 minute ki default hadd hai. Offline Colab ka waqt alag record karna hoga.
- [redexter/ledger.py](../redexter/ledger.py) Do registers. `AppRecord` kis APK ki baat hai, `RunRecord` us par kya hua. App ID aur hash ki same jori ko dobara nahi likhta. Run rows append hoti hain. Device aur AI results ko automatically poora bharna baqi hai.

### APK se project tak

- [redexter/stages/__init__.py](../redexter/stages/__init__.py) Is package ke kaam ka chhota sa ta’aruf.
- [redexter/stages/extract.py](../redexter/stages/extract.py) APK ka SHA-256, yani file ki pehchan, likhta hai. JADX se `raw/`, Apktool se `decoded/` banata hai. Pehli build ki koshish aur logs save karta hai. Purana folder milne par reuse ho sakta hai. Har naye APK ke liye naya run folder rakho.
- [redexter/stages/builder.py](../redexter/stages/builder.py) Gradle project banane ka manager hai. Yeh file pehle project ka wrapper dhoondti hai, warna system Gradle. Task, waqt, output aur exit code ko `BuildResult` mein rakhti hai. Timeout par 124. `save_checkpoint` build aur cache chhor kar copy banata hai.
- [redexter/stages/pruner.py](../redexter/stages/pruner.py) Library doosron ka tayyar code hoti hai. APK ke `META-INF/*.version` aur kuch khaas Java files se pehchanta hai. Working copy se library folders hata kar Gradle ko Maven se library lene ka naam aur version deta hai. Gson, RxJava, RxAndroid aur Simple XML ke kuch versions default andazay hain. Report mein file count isi qadam par liya jata hai.
- [redexter/stages/stabilizer.py](../redexter/stages/stabilizer.py) Raw ki nayi copy banata hai. Gradle files, SDK, manifest aur wrapper set karta hai. Pruner ko bulata hai. Purani generated `R.java` aur `BuildConfig.java` hatata hai. Styles aur stretch hone wali `.9.png` images Apktool se leta hai. XML mein `1,204.7059` ko `1204.7059` karta hai. Duplicate Android library attributes par ek retry hai. Phir resources, Java aur APK isi order mein check hotay hain. Isi file ka broad prefix rule abhi kuch zaroori resources bhi hata sakta hai.

### Error ka pata lagana

- [redexter/analysis/__init__.py](../redexter/analysis/__init__.py) Analysis package ka ta’aruf. Is hisse mein code ko parh kar uski banawat samjhi jati hai.
- [redexter/analysis/java_parser.py](../redexter/analysis/java_parser.py) Tree-sitter Java ko ek darakht jaisi list mein samajhta hai jise AST kehte hain. Class ke andar kaam karne wale functions ko methods kehte hain. Parser har method ki lines, bytes, inputs, output aur calls nikalta hai. `find_enclosing_method` error wali line ka method dhoondta hai. Imports aur type names se files ke rishte ka andaza lagta hai.
- [redexter/analysis/javac_parser.py](../redexter/analysis/javac_parser.py) Java compiler `javac` ki lambi report ko file, line, message aur missing naam mein todta hai. Ek file ki errors ikatthi karta hai. Agar A ko Helper chahiye aur Helper bhi toota hai to pehle Helper ko dekhne ki koshish karta hai. Ranking ek andaza hai.
- [redexter/analysis/smali_aligner.py](../redexter/analysis/smali_aligner.py) Sab `smali*` folders ki index banata hai. Class, method, inputs aur output milata hai. `add(II)I` ka matlab do integer andar aur ek integer bahar. Agar poora type naam nahi milta to chhote naam ka sirf ek mumkin match bhi accept karta hai. Kai milen to ambiguous, koi na mile to unresolved. Match ka matlab sahi jagah milna hai. Logic ko phir bhi test karna hai.

### AI se madad aur jawab ki jaanch

- [redexter/repair/__init__.py](../redexter/repair/__init__.py) AI repair wale Python package ka ta’aruf.
- [redexter/repair/prompts.py](../redexter/repair/prompts.py) Sawal aur jawab ka format. C mein Java aur error. D mein match milne par Smali bhi. File ka hash, method aur attempt number request ki pehchan ka hissa hain. `JSONL` mein har line ek alag record hai.
- [redexter/repair/validator.py](../redexter/repair/validator.py) Dekhta hai ke baqi file bachi hai, method ka naam aur types wahi hain aur body khaali ya kuch aam fake answers mein nahi badli. Agar Smali wali koi call gayab ho to warning deta hai. Har ghalat jawab pakarna abhi mumkin nahi. Counter ka asli Reset bhi zero deta hai, is liye context zaroori hai.
- [redexter/repair/loop.py](../redexter/repair/loop.py) Compile karta hai, problem chunta hai, jawab mangta hai, hash aur validator check karta hai. Temporary copy par dobara compile karta hai. Behtari mile to diye gaye project mein edit likhta hai. Is liye C aur D ke liye hamesha alag copies chahiye. Report mein diff yani pehle aur baad ka farq aur decision aata hai. Default `clean_build` sirf Java compile tak hai.
- [notebooks/repair.ipynb](../notebooks/repair.ipynb) Google Colab par Qwen model load karta hai. Har request ka jawab, token ginti aur waqt likhta hai. Pehle se saved IDs skip karta hai. Queue chalane wali line commented hai. Default folder `./colab_run` hai. Restart ke baad files bachane ke liye permanent storage configure karo. Cost formula ek estimate hai.

### Phone aur automated tests

- [redexter/verify/__init__.py](../redexter/verify/__init__.py) Android par chalane wale hisse ka ta’aruf.
- [redexter/verify/runtime.py](../redexter/verify/runtime.py) ADB se device dhoondta hai, APK install aur launch karta hai, Monkey se random actions aur logcat se crashes dekhta hai. **Pehle usi package ki existing app uninstall karta hai. Personal phone ka data ja sakta hai. Sirf disposable emulator use karo.** Boot check mein Monkey exit code shamil nahi. Screen ka expected number parhne wala test abhi baqi hai.
- [tests/test_smali_alignment.py](../tests/test_smali_alignment.py) Teen tests. Same naam ke alag inputs, constructor, array aur class ke andar class ka match. Do mumkin Box types par guess se bachna. Line number se method dhoondna.
- [tests/test_repair_loop.py](../tests/test_repair_loop.py) Chaar tests. Fake patch rokna, fixed jawab ko do baar chala kar same result paana, compile ke baad ghalat arithmetic pakarna aur Helper ko pehle rakhna. Chhota Java program asli javac se chalta hai. Is mein Android device ki zaroorat nahi.

### fixtures/Counter ke 15 files

Fixture ka matlab hamari banayi hui chhoti practice app hai. F-Droid ka `tsukanov_counter` doosri app hai. Neeche ke naam `fixtures/Counter/` se shuru samjho.

- [settings.gradle](../fixtures/Counter/settings.gradle) Project ka naam Counter, uska `:app` hissa aur Google aur Maven Central jaisi libraries milne ki jagah set karta hai.
- [build.gradle](../fixtures/Counter/build.gradle) Poore project ka Android Gradle Plugin 8.7.3 set karta hai. Yeh plugin Gradle ko Android app banana sikhata hai.
- [gradle.properties](../fixtures/Counter/gradle.properties) Gradle ki memory, UTF-8 text, AndroidX aur resource names ki settings hain.
- [gradlew](../fixtures/Counter/gradlew) Linux aur macOS ka launcher. Java dhoond kar wrapper JAR ko tumhara command deta hai.
- [gradlew.bat](../fixtures/Counter/gradlew.bat) Windows par isi kaam ki batch script.
- [gradle/wrapper/gradle-wrapper.jar](../fixtures/Counter/gradle/wrapper/gradle-wrapper.jar) Gradle shuru karne wala compiled helper. Archive ki integrity check hui. Iska internal bytecode review nahi hua.
- [gradle/wrapper/gradle-wrapper.properties](../fixtures/Counter/gradle/wrapper/gradle-wrapper.properties) Wrapper ko Gradle 8.10.2 lene ka URL aur cache ki jagah batata hai. System Gradle ki version alag ho sakti hai.
- [app/build.gradle](../fixtures/Counter/app/build.gradle) Sirf Counter app ki recipe. App ID, min SDK 24, compile aur target 34, Java 17, AppCompat, Kotlin BOM aur JUnit. Release mein names chhotay karna off hai.
- [app/src/main/AndroidManifest.xml](../fixtures/Counter/app/src/main/AndroidManifest.xml) Android ko app ka label, theme aur sab se pehle khulne wali MainActivity batata hai.
- [CounterState.java](../fixtures/Counter/app/src/main/java/com/redexter/counter/CounterState.java) Hisaab ka hissa. `increment` ek jama karta hai, `reset` zero deta hai. Isay screen ke baghair test kar sakte ho.
- [MainActivity.java](../fixtures/Counter/app/src/main/java/com/redexter/counter/MainActivity.java) Screen ka controller. Purana count parhta hai, button dabne par hisaab mangta hai, naya count bachata aur dikhata hai.
- [res/layout/activity_main.xml](../fixtures/Counter/app/src/main/res/layout/activity_main.xml) Screen ka naqsha. Ek number aur neeche do buttons. Inke IDs se Java ko pata chalta hai kis cheez ko badalna hai.
- [res/values/strings.xml](../fixtures/Counter/app/src/main/res/values/strings.xml) App aur buttons ke lafz ek jagah rakhta hai.
- [res/values/themes.xml](../fixtures/Counter/app/src/main/res/values/themes.xml) AppCompat ka DayNight aur DarkActionBar style chunta hai.
- [CounterLogicTest.java](../fixtures/Counter/app/src/test/java/com/redexter/counter/CounterLogicTest.java) JUnit se do increments aur reset ka hisaab check karta hai. App band kar ke kholne par value bachi ya nahi, yeh test nahi dekhta. Yeh Python ke saat tests se alag hai.

### Data aur results ko kaise parho

- [manifests/apps.csv](../manifests/apps.csv) Har enrolled ya excluded APK ki identity, version, hash, license, source revision, category aur role. 1 fixture, 5 pilot, 5 eval, 5 excluded. Do alag packages ka ID `notes` hai. Unique ID ke liye package aur version saath rakho.
- [manifests/fdroid_candidates.json](../manifests/fdroid_candidates.json) 19 examined releases ki bari list. URL, size, DEX count, native libraries, Kotlin clues, source aur eligibility. Birday, browser, flashlight aur tuner ki entries apps.csv mein nahi hain. Final study mein ye farq document karo.
- [manifests/pilots.json](../manifests/pilots.json) Paanch practice apps ka chhota map. ID se APK path, version aur hash milta hai.
- [manifests/toolchain.json](../manifests/toolchain.json) Saved machine par Java 21, JADX 1.5.7, Apktool 3.0.3, ADB, SDK aur system Gradle 9.9.3 ki detail. Wrapper ki version alag file mein hai.
- [results/runs.csv](../results/runs.csv) Har recorded run ka stage, exit, build, boot, checks, time aur log path. Counter D par `pending_device` hai. Converter C/D ki reports local runs mein hain. Kuch versions ka log path ek hi hai, is liye purane logs overwrite ho sakte hain.
- [results/pilot_baseline_summary.json](../results/pilot_baseline_summary.json) Pehli paanch apps ki comparison. Raw build, Java files, libraries aur Smali matches. Converter ka 9,453/10,378 yahan se hai.
- [results/pilot_baseline_v2.json](../results/pilot_baseline_v2.json) Doosre rules ke baad bhi paanchon resources par rukin. Java errors ka zero yahan Java test na chalne ki wajah se hai.
- [results/pilot_baseline_v3.json](../results/pilot_baseline_v3.json) Converter resources se aage gaya aur Java compiler ne 9 errors report kiye. Baqi chaar pehle rukin.
- [results/pilot_baseline_v5.json](../results/pilot_baseline_v5.json) Sirf teen apps. Converter ki pruning ke waqt 218 Java files, 100 reported errors. OpenCalculator aur Notepad resources par rukin. Alag v4 JSON tracked nahi hai.
- [results/pilot_requests.jsonl](../results/pilot_requests.jsonl) Converter ke 5 methods ke do-do sawal. Har record attempt 1 hai. C mein Java, D mein saath Smali. Export mein neighbor signatures khaali hain.
- [results/pilot_responses.jsonl](../results/pilot_responses.jsonl) Model ke 10 jawab, suggested methods, explanation, tokens aur time. Jawab mil jana aur uska accept hona alag counts hain.
- [results/colab_runtime_metadata.json](../results/colab_runtime_metadata.json) NVIDIA L4, Qwen2.5-Coder-7B-Instruct, software versions aur decoding ki settings. Model revision `main` hai. Repeat study ke liye model ki exact commit ID likho.

### Local machine par extra folders

- `inputs/counter.apk` practice input hai. Paanch selected APKs isi folder mein hain. `inputs/candidates/` mein saare 19 downloads hain. Har candidate aur pilot ka local hash saved record se mila.
- `tools/jadx/` aur `tools/apktool/` bahar ke programs hain. Yeh ReDexter ke apne Python modules se alag hain.
- `runs/` ke andar counter, unitconverterultimate, opencalculator, notepad, tsukanov_counter aur deskclock hain. `input.sha256` original file ki pehchan hai. `jadx_export.log`, `apktool_decode.log`, `raw_build.log` pehle qadam ka record hain.
- Har run ka `raw/` pehla export, `decoded/` Smali aur XML, `deterministic*/` rules wali copies aur `logs_deterministic/` build reports hain. `01` resources, `01b` retry, `02` Java, `03` APK. Har run har qadam tak nahi pohncha.
- Converter ke `arm_C/` aur `arm_D/` alag experiment copies hain. `repair_artifacts/` ke report JSON mein har try ka reason hai. Counter ka result `repaired_d/app/build/outputs/apk/debug/app-debug.apk` aur proof `logs_repaired/assembleDebug.log` hai.
- `.venv/` Python environment, `redexter.egg-info/` installed package ki detail, `.pytest_cache/` pichle test runs aur `__pycache__/` Python ki compiled copies hain. Android ke `.gradle/`, `build/` aur `local.properties` local working files hain. `.git/` version history hai. `.agents/`, `.aws/`, `.codex/` workspace ke reserved folders hain.
- Downloaded libraries, generated third-party code, caches aur binaries ko ek ek source file ki tarah review nahi kiya. In folders ka role aur project ke relevant inputs, logs aur outputs check kiye.

## Khud saboot dekhne ki chhoti practice

Project root se yeh commands is existing workspace mein saved result dikhati hain. In se phone par kuch install nahi hota.

```bash
.venv/bin/redexter --help
.venv/bin/pytest -q
cat runs/counter/logs_deterministic/02_javac.log
cat runs/counter/repair_artifacts/*report.json
tail -10 runs/counter/logs_repaired/assembleDebug.log
.venv/bin/redexter align --java-dir runs/counter/deterministic/app/src/main/java --decoded-dir runs/counter/decoded
cat runs/unitconverterultimate/repair_artifacts/*report.json
```

Khud se poochho ke do errors ek patch se kyun gaye, 9/9 match ke baad bhi device check kyun chahiye, aur 10 answers ke baad bhi dono arms kyun ruk gaye. Jawab upar Counter ki kahani aur neeche replay ke hisse mein hain.

## Research se pehle ka kaam

1. **Sahi masla sahi jagah bhejo.** OpenCalculator ka `drawable/material_switch.xml` aur Notepad ka `color/material_red` raw mein hain. Cleanup dono ke `material_` naam hata sakta hai. Library mein asli replacement verify karke hi hatao. Dono cases ke tests likho aur fresh builds se asar naapo.
2. **Converter ko dobara naapna.** `02b_javac_kotlin_stdlib.log` mein 64 okhttp3, 15 okio, 16 retrofit2 aur 5 app diagnostics hain. Aakhri 5 mein 3 Name access aur 2 duplicate getters hain. Libraries ki compatible versions confirm karo. Duplicate getter ki body badalne se duplicate declaration nahi jayegi. Aise cases ko pehle class level par alag classify karo. Baad mein naya log banao.
3. **Replay theek karo.** Pehla getCurrency jawab C aur D dono mein reject hua. Loop ne isi method ki try 2 maangi, file mein sirf try 1 thi. Missing jawab par pending request save karo. Wapas aane par wahi state resume karo. Export aur replay ek hi prompt builder aur same context use karein. Request ID mein prompt version, actual prompt aur app identity bhi bind karo.
4. **Ghalat success roko.** Agar nayi build Java tak pohnchi hi nahi to parser ko zero errors mil sakti hain. Isay improvement na gino. Java compile, APK assemble, install, launch aur behavior ko alag columns do. CLI mein early failure ka nonzero exit aur asli app metadata likho. Nayi app ko Counter ka MIT, version 1 aur fixture role dene wali hardcoding hatao.
5. **Demo repeat karo.** Fresh clone se Counter build, input copy, extract, stabilize, saved patch replay, assemble aur emulator checks automate karo. Abhi Counter ki replay report local hai. Public repo mein fixture ka replay input aur script bhi chahiye. Demo mein batana ke jawab saved tha ya live.
6. **Pehle practice phir final paper.** Ek hi rules version par sab paanch pilots chalao. Agar kam az kam do apps mein model ke laayak method errors na milen to pehle blockers ki study likho. Chhote method experiment ka result poori app ka result na samjho.
7. **Imtehan ke rules pehle likho.** 15 alag apps target hain, filhaal 5 eval labels hain. Har app ke kam az kam 3 expected kaam original par do baar test karo. Asli source aur final answers AI se alag rakho. A raw, B rules, C aur D alag B copies. D mein sirf matching Smali extra ho. Model, budget aur stopping rules same hon. Match na mile to record karo.
8. **Result ka hisaab.** Har arm ke liye saare checks pass karne wali apps ko saari enrolled apps se divide karo. Jo shuru mein fail hui woh bhi total mein rahen. Dono pass, sirf C, sirf D aur dono fail alag dikhao. Agar 15 mein 3 sirf D aur 1 sirf C se pass hon to farq 2/15 ya 13.3 percentage points hai. Yeh sirf misaal hai. Token cost, waqt, failures aur chhote sample ki uncertainty bhi likho.
