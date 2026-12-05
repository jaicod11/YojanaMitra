# Translations to review: Hindi and Telugu

Every Hindi and Telugu string the app shows, for a fluent reader to check.
They were written for a person at a village office or a Meeseva centre:
plain words, not literal or bureaucratic ones. "Scheme" is always योजना /
పథకం. **None has been reviewed yet.** When a row is checked, change its
"reviewed?" cell to `yes`.

- **Where they live:** the UI's strings are in
  [frontend/src/lib/i18n.ts](../frontend/src/lib/i18n.ts). The notice is in
  `NOTICE` in [backend/app/main.py](../backend/app/main.py), and the
  limits' messages in `MESSAGES` in
  [backend/app/limits.py](../backend/app/limits.py). The income
  question's three rows (`income.*`) come from
  [frontend/src/lib/income-basis.json](../frontend/src/lib/income-basis.json),
  which was written in CHANGES_SINCE_FREEZE #18; only their labels are here.
  The words those buttons send are in the same file and are not shown.
- **Kept in step:** `src/lib/i18n.test.ts` fails if a UI key is missing here
  or its text here differs from the code. `tests/backend/test_main.py` does
  the same for the notice, and `tests/backend/test_limits.py` for the
  limits. A changed string therefore needs its row here changed too; set
  "reviewed?" back to `no` when the meaning changes.
- **Placeholders** such as `{n}`, `{label}` and `{language}` are filled in by
  the app. Numbers are shown in the Indian style with Latin digits
  (1,50,000) in all three languages.
- **Not translated, by design:** scheme names, the scheme's own text (rules,
  cited clauses, conditions, documents: the corpus is English), the
  person's own words, state names, and values the API sends as English
  words (an occupation such as "farmer"). Reasons and follow-up questions
  come from the API already in the search's language.

## Strings I was unsure about

| key | Why |
|---|---|
| `error.code` | Hindi uses the loanword "एरर कोड", which people at a CSC know better than "त्रुटि कोड". |
| `check.no_checkable_rules`, `check.nothing_about_you` | Telugu says "ఆటోమేటిక్‌గా". The backend's own reasons say "స్వయంచాలకంగా", which is more formal; the two now differ. |
| `option.caste_category.OBC` | Telugu adds "BC", the name used in Andhra Pradesh and Telangana, to OBC. The central and state lists are not the same, so this may mislead. |
| `option.caste_category.General` | Telugu adds "OC", the local name for the general category. |
| `option.education_stage.undergraduate`, `option.education_stage.postgraduate` | Hindi gives examples (बीए, बीएससी…); B.Tech and similar are not named. Telugu says only "డిగ్రీ", which some may read as excluding engineering. |
| `option.education_stage.higher_secondary` | Telugu adds "ఇంటర్", as class 11–12 is called in both Telugu states. |
| `option.marital_status.widowed`, `option.marital_status.abandoned`, `option.marital_status.separated` | Plain but direct wording about a sensitive situation; a reviewer may prefer a gentler form. |
| `field.marital_status` | Hindi keeps the form word "वैवाहिक स्थिति"; Telugu uses the more common "వివాహ స్థితి". |
| `field.disability_percent`, `check.category`, `value.disability` | Hindi uses the government's "दिव्यांगता"; Telugu "వైకల్యం". |
| `card.extra` | "Also noted for this scheme" lists conditions that were not checked, so both languages say "the scheme's other conditions", not a literal "also noted". |
| `results.found`, `results.count.*` | Written as "label: number" in Hindi and Telugu, so they read correctly for 1 and for many without plural forms. |
| `value.no` | Telugu "కాదు" ("is not") fits yes/no fields such as BPL; "లేదు" ("there isn't") may read better for some of them. |
| `clarify.round` | Word order changed: "सवाल 2 (कुल 3 में से)", "ప్రశ్న 2 (మొత్తం 3లో)". |
| `speech.privacy` | Names the browser maker as "your browser's company" (ब्राउज़र की कंपनी, బ్రౌజర్ తయారీ సంస్థ); Chrome, Google, Safari and Apple stay in English letters, as people see them on screen. "Record" is the borrowed word (रिकॉर्ड, రికార్డ్), as on a phone's recorder. |
| `speech.*`, `listen.*` | "Voice input" is said as "writing by speaking" (बोलकर लिखना, మాట్లాడి రాయడం), and Listen as plain "listen"/"stop" (सुनें/रोकें, వినండి/ఆపండి). |
| `backend.notice` | The scheme name the person typed stays as they wrote it, usually in English letters, at the start of the sentence. |


## Page, header and shared buttons

| key | English | Hindi | Telugu | reviewed? |
|---|---|---|---|---|
| `page.title` | YojanaMitra — Find government schemes for you | YojanaMitra — आपके लिए सरकारी योजनाएँ खोजें | YojanaMitra — మీకు సరిపోయే ప్రభుత్వ పథకాలు వెతకండి | no |
| `header.tagline` | Government schemes, made simpler | सरकारी योजनाएँ, आसान भाषा में | ప్రభుత్వ పథకాలు, సులభంగా | no |
| `header.chooseLanguage` | Choose language | भाषा चुनें | భాష ఎంచుకోండి | no |
| `language.en` | English | अंग्रेज़ी | ఇంగ్లీషు | no |
| `language.hi` | Hindi | हिंदी | హిందీ | no |
| `language.te` | Telugu | तेलुगु | తెలుగు | no |
| `action.tryAgain` | Try again | फिर से कोशिश करें | మళ్లీ ప్రయత్నించండి | no |
| `action.startOver` | Start over | शुरू से करें | మొదటి నుంచి మొదలుపెట్టండి | no |
| `action.goHome` | Go home | मुख्य पेज पर जाएँ | హోమ్ పేజీకి వెళ్లండి | no |
| `action.updateResults` | Update results | नतीजे अपडेट करें | ఫలితాలు అప్‌డేట్ చేయండి | no |

## Input and loading screens

| key | English | Hindi | Telugu | reviewed? |
|---|---|---|---|---|
| `input.trust` | Trusted guidance, in your language | भरोसेमंद जानकारी, आपकी अपनी भाषा में | నమ్మకమైన సమాచారం, మీ భాషలోనే | no |
| `input.heading` | Find the right government support for you. | अपने लिए सही सरकारी मदद ढूँढें। | మీకు సరైన ప్రభుత్వ సహాయం వెతకండి. | no |
| `input.intro` | Tell us about your work, family, income, or needs in your own words. We’ll help identify schemes that may fit. | अपने काम, परिवार, आमदनी या ज़रूरतों के बारे में अपने शब्दों में बताइए। हम ऐसी योजनाएँ ढूँढने में मदद करेंगे जो आपके काम आ सकती हैं। | మీ పని, కుటుంబం, ఆదాయం లేదా అవసరాల గురించి మీ మాటల్లోనే చెప్పండి. మీకు సరిపోయే పథకాలను గుర్తించడంలో మేము సహాయం చేస్తాం. | no |
| `input.label` | Describe your situation in a few sentences | कुछ वाक्यों में अपनी स्थिति बताइए | మీ పరిస్థితిని కొన్ని వాక్యాల్లో చెప్పండి | no |
| `input.placeholder` | For example: I am a farmer in Andhra Pradesh with 2 acres of land. My daughter is studying in Class 11. | जैसे: मैं आंध्र प्रदेश का किसान हूँ, मेरे पास 2 एकड़ ज़मीन है। मेरी बेटी 11वीं कक्षा में पढ़ती है। | ఉదాహరణకు: నేను ఆంధ్రప్రదేశ్‌లో రైతును, నాకు 2 ఎకరాల భూమి ఉంది. నా కూతురు 11వ తరగతి చదువుతోంది. | no |
| `speech.start` | Start voice input | बोलकर लिखना शुरू करें | మాట్లాడి రాయడం మొదలుపెట్టండి | no |
| `speech.stop` | Stop voice input | बोलकर लिखना बंद करें | మాట్లాడి రాయడం ఆపండి | no |
| `speech.listening` | Listening… speak now | सुन रहे हैं… अब बोलिए | వింటున్నాం… ఇప్పుడు మాట్లాడండి | no |
| `speech.stopped` | Stopped listening. Check the text, then send it yourself. | सुनना बंद हुआ। लिखा हुआ जाँच लें, फिर खुद भेजें। | వినడం ఆగింది. రాసినది సరిచూసుకుని, మీరే పంపండి. | no |
| `speech.privacy` | Your browser’s maker turns your speech into text (Google in Chrome, Apple in Safari). YojanaMitra records nothing: the text only appears here, for you to check and send yourself. | आपकी आवाज़ को लिखे हुए शब्दों में आपके ब्राउज़र की कंपनी बदलती है (Chrome में Google, Safari में Apple)। YojanaMitra कुछ रिकॉर्ड नहीं करता: लिखा हुआ सिर्फ़ यहाँ दिखता है, ताकि आप उसे जाँचकर खुद भेजें। | మీ మాటను అక్షరాలుగా మార్చేది మీ బ్రౌజర్ తయారీ సంస్థ (Chromeలో Google, Safariలో Apple). YojanaMitra ఏదీ రికార్డ్ చేయదు: రాసినది ఇక్కడ మాత్రమే కనిపిస్తుంది, మీరు సరిచూసుకుని మీరే పంపడానికి. | no |
| `speech.numberHint` | Please type the number in digits (for example 52): a number in words can’t be read. | कृपया संख्या अंकों में लिखिए (जैसे 52): शब्दों में लिखी संख्या पढ़ी नहीं जा सकती। | దయచేసి సంఖ్యను అంకెల్లో రాయండి (ఉదాహరణకు 52): మాటల్లో ఉన్న సంఖ్యను చదవలేం. | no |
| `speech.error.permission` | The microphone is blocked. Allow it for this site in your browser’s settings, then try again. | माइक्रोफ़ोन की अनुमति नहीं है। ब्राउज़र की सेटिंग में इस साइट के लिए माइक्रोफ़ोन चालू करें, फिर दोबारा कोशिश करें। | మైక్రోఫోన్‌కు అనుమతి లేదు. బ్రౌజర్ సెట్టింగ్స్‌లో ఈ సైట్‌కు మైక్రోఫోన్ అనుమతించి, మళ్లీ ప్రయత్నించండి. | no |
| `speech.error.noSpeech` | We didn’t hear anything. Check your microphone and try again. | कुछ सुनाई नहीं दिया। माइक्रोफ़ोन जाँचें और फिर कोशिश करें। | ఏమీ వినిపించలేదు. మైక్రోఫోన్ సరిచూసి మళ్లీ ప్రయత్నించండి. | no |
| `speech.error.audioCapture` | No microphone was found, or another app is using it. | कोई माइक्रोफ़ोन नहीं मिला, या कोई दूसरा ऐप उसे इस्तेमाल कर रहा है। | మైక్రోఫోన్ కనిపించలేదు, లేదా వేరే యాప్ దాన్ని వాడుతోంది. | no |
| `speech.error.network` | Voice input needs the internet: your browser sends the sound to its speech service. Check your connection and try again. | बोलकर लिखने के लिए इंटरनेट चाहिए: ब्राउज़र आवाज़ को अपनी सेवा तक भेजता है। कनेक्शन जाँचें और फिर कोशिश करें। | మాట్లాడి రాయడానికి ఇంటర్నెట్ కావాలి: బ్రౌజర్ మీ గొంతును తన సేవకు పంపుతుంది. కనెక్షన్ సరిచూసి మళ్లీ ప్రయత్నించండి. | no |
| `speech.error.language` | This browser can’t take voice input in this language. Please type instead. | यह ब्राउज़र इस भाषा में बोलकर लिखना नहीं ले सकता। कृपया टाइप करें। | ఈ బ్రౌజర్ ఈ భాషలో మాట్లాడి రాయడాన్ని తీసుకోలేదు. దయచేసి టైప్ చేయండి. | no |
| `speech.error.other` | Voice input stopped because of an error. Try again, or type instead. | किसी गड़बड़ी से बोलकर लिखना रुक गया। फिर कोशिश करें, या टाइप करें। | ఏదో లోపం వల్ల మాట్లాడి రాయడం ఆగిపోయింది. మళ్లీ ప్రయత్నించండి, లేదా టైప్ చేయండి. | no |
| `input.privacy` | Do not include Aadhaar numbers or bank details. | आधार नंबर या बैंक की जानकारी न लिखें। | ఆధార్ నంబర్ లేదా బ్యాంక్ వివరాలు రాయకండి. | no |
| `input.submit` | Find schemes | योजनाएँ खोजें | పథకాలు వెతకండి | no |
| `loading.heading` | Understanding your situation... | आपकी स्थिति समझ रहे हैं... | మీ పరిస్థితిని అర్థం చేసుకుంటున్నాం... | no |
| `loading.body` | We’re checking your details against relevant schemes. | हम आपकी जानकारी को संबंधित योजनाओं से मिला रहे हैं। | మీ వివరాలను సంబంధిత పథకాలతో సరిపోలుస్తున్నాం. | no |
| `loading.slow` | Still checking — this can take up to a minute. | अभी जाँच चल रही है — इसमें एक मिनट तक लग सकता है। | ఇంకా తనిఖీ చేస్తున్నాం — దీనికి ఒక నిమిషం వరకు పట్టవచ్చు. | no |
| `loading.startingUp` | The server is starting up. The first search after a restart can take a minute or two longer. | सर्वर शुरू हो रहा है। दोबारा शुरू होने के बाद पहली खोज में एक-दो मिनट ज़्यादा लग सकते हैं। | సర్వర్ ప్రారంభమవుతోంది. మళ్లీ ప్రారంభమైన తర్వాత మొదటి శోధనకు ఒకటి రెండు నిమిషాలు ఎక్కువ పట్టవచ్చు. | no |

## Errors and the app shell

| key | English | Hindi | Telugu | reviewed? |
|---|---|---|---|---|
| `error.network.title` | We can’t reach the server | सर्वर से संपर्क नहीं हो पा रहा | సర్వర్‌ను చేరుకోలేకపోతున్నాం | no |
| `error.network.body` | We couldn't reach the YojanaMitra server. It may be offline, or your connection may have dropped. | YojanaMitra के सर्वर से संपर्क नहीं हो सका। हो सकता है सर्वर बंद हो, या आपका इंटरनेट कनेक्शन टूट गया हो। | YojanaMitra సర్వర్‌ను చేరుకోలేకపోయాం. సర్వర్ ఆగిపోయి ఉండవచ్చు, లేదా మీ ఇంటర్నెట్ కనెక్షన్ తెగిపోయి ఉండవచ్చు. | no |
| `error.timeout.title` | This is taking too long | इसमें बहुत ज़्यादा समय लग रहा है | దీనికి చాలా సమయం పడుతోంది | no |
| `error.timeout.body` | The server did not answer within {seconds} seconds. It may be busy; please try again. | सर्वर ने {seconds} सेकंड में जवाब नहीं दिया। शायद वह व्यस्त है; कृपया फिर से कोशिश करें। | సర్వర్ {seconds} సెకన్లలో జవాబు ఇవ్వలేదు. అది బిజీగా ఉండవచ్చు; దయచేసి మళ్లీ ప్రయత్నించండి. | no |
| `error.http.title` | The server ran into a problem | सर्वर में कोई दिक्कत आ गई | సర్వర్‌లో సమస్య వచ్చింది | no |
| `error.http.body` | Something went wrong. Please try again. | कुछ गड़बड़ हो गई। कृपया फिर से कोशिश करें। | ఏదో పొరపాటు జరిగింది. దయచేసి మళ్లీ ప్రయత్నించండి. | no |
| `error.response.title` | Something went wrong | कुछ गड़बड़ हो गई | ఏదో పొరపాటు జరిగింది | no |
| `error.response.body` | The server sent a response we couldn't read. | सर्वर से आया जवाब हम पढ़ नहीं पाए। | సర్వర్ పంపిన జవాబును మేము చదవలేకపోయాం. | no |
| `error.config.title` | The app isn’t connected to a server | ऐप किसी सर्वर से जुड़ा नहीं है | యాప్ ఏ సర్వర్‌కూ కనెక్ట్ కాలేదు | no |
| `error.config.body` | This app is not connected to a server: VITE_API_BASE_URL is not set. | यह ऐप किसी सर्वर से जुड़ा नहीं है: VITE_API_BASE_URL सेट नहीं है। | ఈ యాప్ ఏ సర్వర్‌కూ కనెక్ట్ కాలేదు: VITE_API_BASE_URL సెట్ చేయలేదు. | no |
| `error.busy.title` | The server is busy | सर्वर अभी व्यस्त है | సర్వర్ బిజీగా ఉంది | no |
| `error.busy.body` | Other searches are running right now. Please try again in a minute. | अभी दूसरी खोजें चल रही हैं। कृपया एक मिनट बाद फिर कोशिश करें। | ఇప్పుడు వేరే శోధనలు జరుగుతున్నాయి. దయచేసి ఒక నిమిషం తర్వాత మళ్లీ ప్రయత్నించండి. | no |
| `error.rateMinute.title` | Too many searches | बहुत ज़्यादा खोजें | చాలా ఎక్కువ శోధనలు | no |
| `error.rateMinute.body` | Several searches came from your connection in the last minute. Please wait a minute and try again. | पिछले एक मिनट में आपके कनेक्शन से कई खोजें हुईं। कृपया एक मिनट रुककर फिर कोशिश करें। | గత నిమిషంలో మీ కనెక్షన్ నుంచి చాలా శోధనలు వచ్చాయి. దయచేసి ఒక నిమిషం ఆగి మళ్లీ ప్రయత్నించండి. | no |
| `error.rateDay.title` | Today’s limit is reached | आज की सीमा पूरी हो गई | ఈ రోజు పరిమితి పూర్తయింది | no |
| `error.rateDay.body` | Your connection has reached today’s limit of searches. Please try again tomorrow. | आपके कनेक्शन से आज की खोजों की सीमा पूरी हो गई है। कृपया कल फिर कोशिश करें। | మీ కనెక్షన్ నుంచి ఈ రోజు శోధనల పరిమితి పూర్తయింది. దయచేసి రేపు మళ్లీ ప్రయత్నించండి. | no |
| `error.dailyCap.title` | Today’s new searches are used up | आज की नई खोजें पूरी हो गईं | ఈ రోజు కొత్త శోధనలు అయిపోయాయి | no |
| `error.dailyCap.body` | This free service can answer only a limited number of new searches each day, and today’s are used up. Please try again tomorrow. | यह मुफ़्त सेवा हर दिन सीमित नई खोजों का ही जवाब दे सकती है, और आज की खोजें पूरी हो गई हैं। कृपया कल फिर कोशिश करें। | ఈ ఉచిత సేవ రోజుకు పరిమిత సంఖ్యలో కొత్త శోధనలకే జవాబు ఇవ్వగలదు, ఈ రోజువి అయిపోయాయి. దయచేసి రేపు మళ్లీ ప్రయత్నించండి. | no |
| `error.serverSaid` | The server said: | सर्वर का संदेश: | సర్వర్ సందేశం: | no |
| `error.code` | Error code {status} | एरर कोड {status} | ఎర్రర్ కోడ్ {status} | no |
| `error.staleResults` | The results below are from before your latest change. | नीचे दिए नतीजे आपके पिछले बदलाव से पहले के हैं। | కింద ఉన్న ఫలితాలు మీ చివరి మార్పుకు ముందువి. | no |
| `root.notFound.title` | Page not found | पेज नहीं मिला | పేజీ దొరకలేదు | no |
| `root.notFound.body` | The page you're looking for doesn't exist or has been moved. | आप जो पेज ढूँढ रहे हैं, वह मौजूद नहीं है या कहीं और चला गया है। | మీరు వెతుకుతున్న పేజీ లేదు, లేదా వేరే చోటికి మారింది. | no |
| `root.error.title` | This page didn't load | यह पेज खुल नहीं पाया | ఈ పేజీ తెరుచుకోలేదు | no |
| `root.error.body` | Something went wrong on our end. You can try refreshing or head back home. | हमारी तरफ़ से कुछ गड़बड़ हुई। पेज दोबारा खोलकर देखें, या मुख्य पेज पर लौट जाएँ। | మా వైపు ఏదో పొరపాటు జరిగింది. పేజీని మళ్లీ తెరిచి చూడండి, లేదా హోమ్ పేజీకి తిరిగి వెళ్లండి. | no |

## Results and a scheme's card

| key | English | Hindi | Telugu | reviewed? |
|---|---|---|---|---|
| `results.kicker` | Your matches | आपके लिए योजनाएँ | మీకు సరిపోయేవి | no |
| `results.heading` | Schemes worth exploring | ये योजनाएँ देखने लायक हैं | చూడదగిన పథకాలు | no |
| `results.found` | {n} potential matches found | मिलती-जुलती योजनाएँ: {n} | దొరికిన పథకాలు: {n} | no |
| `results.count.eligible` | {n} eligible | पात्र: {n} | అర్హత ఉన్నవి: {n} | no |
| `results.count.needs_checking` | {n} needs checking | जाँच ज़रूरी: {n} | తనిఖీ అవసరం: {n} | no |
| `results.count.not_eligible` | {n} not eligible | पात्र नहीं: {n} | అర్హత లేనివి: {n} | no |
| `results.updating` | Updating your results... | आपके नतीजे अपडेट हो रहे हैं... | మీ ఫలితాలు అప్‌డేట్ అవుతున్నాయి... | no |
| `results.none.title` | No schemes found for this description | इस जानकारी से कोई योजना नहीं मिली | ఈ వివరాలకు ఏ పథకమూ దొరకలేదు | no |
| `results.none.body` | Try describing your work, state, age, income or family in a little more detail. | अपने काम, राज्य, उम्र, आमदनी या परिवार के बारे में थोड़ा और खुलकर बताकर देखें। | మీ పని, రాష్ట్రం, వయస్సు, ఆదాయం లేదా కుటుంబం గురించి ఇంకొంచెం వివరంగా చెప్పి చూడండి. | no |
| `results.disclaimer` | Eligibility is based on the information you shared. Please confirm final requirements on the official scheme website before applying. | पात्रता आपकी दी हुई जानकारी पर आधारित है। आवेदन करने से पहले योजना की सरकारी वेबसाइट पर सारी शर्तें ज़रूर पक्की कर लें। | అర్హత మీరు ఇచ్చిన సమాచారం మీద ఆధారపడి ఉంది. దరఖాస్తు చేసే ముందు పథకం అధికారిక వెబ్‌సైట్‌లో అన్ని నిబంధనలు తప్పకుండా సరిచూసుకోండి. | no |
| `results.searchAgain` | Search again to get results in {language} | {language} में नतीजे पाने के लिए फिर से खोजें | {language}లో ఫలితాలు కావాలంటే మళ్లీ వెతకండి | no |
| `results.searchAgain.button` | Search again | फिर से खोजें | మళ్లీ వెతకండి | no |
| `status.eligible` | Eligible | पात्र | అర్హత ఉంది | no |
| `status.needs_checking` | Needs checking | जाँच ज़रूरी | తనిఖీ అవసరం | no |
| `status.not_eligible` | Not eligible | पात्र नहीं | అర్హత లేదు | no |
| `level.central` | Central | केंद्र | కేంద్ర | no |
| `level.state` | State | राज्य | రాష్ట్ర | no |
| `card.apply` | View & apply on myScheme (official site) | myScheme (सरकारी वेबसाइट) पर देखें और आवेदन करें | myScheme (అధికారిక సైట్)లో చూసి దరఖాస్తు చేయండి | no |
| `card.dependents` | This scheme also has conditions about dependents — check the official page. | इस योजना में आप पर निर्भर परिवार वालों से जुड़ी शर्तें भी हैं — सरकारी पेज पर देख लें। | ఈ పథకంలో మీ మీద ఆధారపడిన కుటుంబ సభ్యుల గురించి కూడా షరతులు ఉన్నాయి — అధికారిక పేజీలో చూడండి. | no |
| `card.checks` | How we checked this ({n}) | हमने कैसे जाँचा ({n}) | మేము ఎలా తనిఖీ చేశాం ({n}) | no |
| `card.caveats` | Conditions to check ({n}) | ये शर्तें जाँच लें ({n}) | తనిఖీ చేయాల్సిన షరతులు ({n}) | no |
| `card.extra` | Also noted for this scheme ({n}) | इस योजना की और शर्तें ({n}) | ఈ పథకానికి ఇంకా ఉన్న షరతులు ({n}) | no |
| `card.rule` | See the exact eligibility rule | पात्रता का असली नियम देखें | అర్హత అసలు నిబంధన చూడండి | no |
| `card.documents` | Documents you may need | ये कागज़ात लग सकते हैं | అవసరమయ్యే పత్రాలు | no |
| `card.date` | Scheme details as of {date} (myScheme) | योजना की जानकारी {date} की है (myScheme) | పథకం వివరాలు {date} నాటివి (myScheme) | no |
| `card.noDate` | Scheme details date not available (myScheme) | योजना की जानकारी किस तारीख़ की है, पता नहीं (myScheme) | పథకం వివరాలు ఏ తేదీవో తెలియదు (myScheme) | no |
| `listen.start` | Listen | सुनें | వినండి | no |
| `listen.stop` | Stop | रोकें | ఆపండి | no |
| `listen.startAria` | Listen to this scheme’s result | इस योजना का नतीजा सुनें | ఈ పథకం ఫలితాన్ని వినండి | no |
| `listen.stopAria` | Stop reading this scheme’s result | इस योजना का नतीजा पढ़ना रोकें | ఈ పథకం ఫలితాన్ని చదవడం ఆపండి | no |
| `note.notVerbatim` | (our reading of the scheme text — verify on the official page) | (योजना के पाठ को हमने ऐसे समझा है — सरकारी पेज पर पक्का कर लें) | (పథకం పాఠాన్ని మేము ఇలా అర్థం చేసుకున్నాం — అధికారిక పేజీలో సరిచూసుకోండి) | no |

## “How we checked this”

| key | English | Hindi | Telugu | reviewed? |
|---|---|---|---|---|
| `outcome.pass` | Passed | मेल खाती है | సరిపోయింది | no |
| `outcome.fail` | Doesn't match | मेल नहीं खाती | సరిపోలేదు | no |
| `outcome.unknown` | Couldn't check | जाँच नहीं हो सकी | తనిఖీ చేయలేకపోయాం | no |
| `check.youSaid` | You said: {value} | आपने बताया: {value} | మీరు చెప్పింది: {value} | no |
| `check.youDidntSay` | You didn't say. | आपने यह नहीं बताया। | మీరు ఇది చెప్పలేదు. | no |
| `check.ruleLabel` | The scheme's rule:  | योजना का नियम:  | పథకం నిబంధన:  | no |
| `check.noRuleText` | From the scheme's details; its text has no sentence for this. | यह योजना के ब्योरे से लिया गया है; उसके पाठ में इसके लिए कोई वाक्य नहीं है। | ఇది పథకం వివరాల నుంచి తీసుకున్నది; దాని పాఠంలో దీని గురించి వాక్యం లేదు. | no |
| `check.notDecisive` | This alone doesn't decide the result. | सिर्फ़ इससे नतीजा तय नहीं होता। | దీని ఒక్కదానితోనే ఫలితం తేలదు. | no |
| `check.income` | Income per year | सालाना आमदनी | సంవత్సర ఆదాయం | no |
| `check.land` | Land | ज़मीन | భూమి | no |
| `check.category` | Caste, minority or disability category | जाति, अल्पसंख्यक या दिव्यांगता की श्रेणी | కులం, మైనారిటీ లేదా వైకల్యం వర్గం | no |
| `check.not_availing_other_scheme` | Not already getting a similar benefit | ऐसा ही कोई लाभ पहले से न मिल रहा हो | ఇలాంటి ప్రయోజనం ఇప్పటికే పొందకపోవడం | no |
| `check.no_checkable_rules` | This scheme's rules couldn't be checked automatically | इस योजना के नियम अपने-आप नहीं जाँचे जा सके | ఈ పథకం నిబంధనలను ఆటోమేటిక్‌గా తనిఖీ చేయలేకపోయాం | no |
| `check.nothing_about_you` | Nothing about you could be checked automatically | आपकी कोई भी जानकारी अपने-आप नहीं जाँची जा सकी | మీ గురించి ఏదీ ఆటోమేటిక్‌గా తనిఖీ చేయలేకపోయాం | no |
| `check.registration_gate` | This scheme's own conditions, beyond board registration | बोर्ड में पंजीकरण के अलावा इस योजना की अपनी शर्तें | బోర్డులో నమోదు కాకుండా, ఈ పథకానికి ఉన్న సొంత షరతులు | no |
| `check.other_condition` | Something you said may bear on a condition we couldn't check | आपकी बताई कोई बात ऐसी शर्त से जुड़ी हो सकती है जिसे हम जाँच नहीं पाए | మీరు చెప్పిన ఏదో విషయం, మేము తనిఖీ చేయలేని ఒక షరతుకు సంబంధించినది కావచ్చు | no |
| `check.stricter_limit` | A stricter limit in the scheme's own text | योजना के पाठ में दी गई ज़्यादा सख़्त सीमा | పథకం పాఠంలోనే ఉన్న ఇంకా కఠినమైన పరిమితి | no |

## Values, fields and options

| key | English | Hindi | Telugu | reviewed? |
|---|---|---|---|---|
| `value.notGiven` | Not given | नहीं बताया | చెప్పలేదు | no |
| `value.yes` | Yes | हाँ | అవును | no |
| `value.no` | No | नहीं | కాదు | no |
| `value.perYear` | {amount} a year | {amount} सालाना | సంవత్సరానికి {amount} | no |
| `value.acre.one` | {n} acre | {n} एकड़ | {n} ఎకరం | no |
| `value.acre.many` | {n} acres | {n} एकड़ | {n} ఎకరాలు | no |
| `value.year.one` | {n} year | {n} साल | {n} సంవత్సరం | no |
| `value.year.many` | {n} years | {n} साल | {n} సంవత్సరాలు | no |
| `value.class` | Class {n} | कक्षा {n} | {n}వ తరగతి | no |
| `value.minority` | Religious minority: {value} | धार्मिक अल्पसंख्यक: {value} | మత మైనారిటీ: {value} | no |
| `value.disability` | Disability: {n}% | दिव्यांगता: {n}% | వైకల్యం: {n}% | no |
| `field.occupation` | Work | काम | పని | no |
| `field.state` | State | राज्य | రాష్ట్రం | no |
| `field.age` | Age | उम्र | వయస్సు | no |
| `field.gender` | Gender | लिंग | లింగం | no |
| `field.annual_income_inr` | Income per year (₹) | सालाना आमदनी (₹) | సంవత్సర ఆదాయం (₹) | no |
| `field.land_acres` | Land (acres) | ज़मीन (एकड़) | భూమి (ఎకరాలు) | no |
| `field.caste_category` | Caste category | जाति वर्ग | కుల వర్గం | no |
| `field.family` | Family | परिवार | కుటుంబం | no |
| `field.education_class` | School class | स्कूल की कक्षा | స్కూల్ తరగతి | no |
| `field.education_stage` | Level of study | पढ़ाई का स्तर | చదువు స్థాయి | no |
| `field.residence` | Village or town | गाँव या शहर | గ్రామం లేదా పట్టణం | no |
| `field.marital_status` | Marital status | वैवाहिक स्थिति | వివాహ స్థితి | no |
| `field.disability_percent` | Disability (%) | दिव्यांगता (%) | వైకల్యం (%) | no |
| `field.is_minority` | Religious minority | धार्मिक अल्पसंख्यक | మత మైనారిటీ | no |
| `field.bpl_household` | Below poverty line (BPL) | गरीबी रेखा से नीचे (BPL) | దారిద్ర్య రేఖకు దిగువ (BPL) | no |
| `field.registered_construction_worker` | Registered with a construction workers' board | भवन निर्माण मज़दूर बोर्ड में पंजीकृत | భవన నిర్మాణ కార్మికుల బోర్డులో నమోదు | no |
| `field.prior_benefit_schemes` | Schemes you already get | जिन योजनाओं का लाभ पहले से मिल रहा है | ఇప్పటికే పొందుతున్న పథకాలు | no |
| `field.applying_for` | Asking for | किसके लिए | ఎవరి కోసం | no |
| `option.gender.female` | Female | महिला | స్త్రీ | no |
| `option.gender.male` | Male | पुरुष | పురుషుడు | no |
| `option.gender.transgender` | Transgender | ट्रांसजेंडर | ట్రాన్స్‌జెండర్ | no |
| `option.caste_category.SC` | Scheduled Caste (SC) | अनुसूचित जाति (SC) | షెడ్యూల్డ్ కులం (SC) | no |
| `option.caste_category.ST` | Scheduled Tribe (ST) | अनुसूचित जनजाति (ST) | షెడ్యూల్డ్ తెగ (ST) | no |
| `option.caste_category.OBC` | Other Backward Class (OBC) | अन्य पिछड़ा वर्ग (OBC) | వెనుకబడిన తరగతులు (BC/OBC) | no |
| `option.caste_category.EWS` | Economically Weaker Section (EWS) | आर्थिक रूप से कमज़ोर वर्ग (EWS) | ఆర్థికంగా బలహీన వర్గం (EWS) | no |
| `option.caste_category.General` | General | सामान्य | జనరల్ (OC) | no |
| `option.education_stage.school` | School (class 1–10) | स्कूल (कक्षा 1–10) | స్కూల్ (1–10 తరగతి) | no |
| `option.education_stage.higher_secondary` | Class 11–12 | कक्षा 11–12 | 11–12 తరగతి (ఇంటర్) | no |
| `option.education_stage.diploma` | Diploma, ITI or polytechnic | डिप्लोमा, ITI या पॉलिटेक्निक | డిప్లొమా, ITI లేదా పాలిటెక్నిక్ | no |
| `option.education_stage.undergraduate` | Undergraduate degree | ग्रेजुएशन (बीए, बीएससी, बीकॉम आदि) | డిగ్రీ | no |
| `option.education_stage.postgraduate` | Postgraduate | पोस्ट-ग्रेजुएशन (एमए, एमएससी आदि) | పీజీ (పోస్ట్ గ్రాడ్యుయేషన్) | no |
| `option.education_stage.doctoral` | PhD or doctoral | PhD या डॉक्टरेट | PhD లేదా డాక్టరేట్ | no |
| `option.residence.rural` | Village (rural) | गाँव (ग्रामीण) | గ్రామం | no |
| `option.residence.urban` | Town or city (urban) | शहर या कस्बा (शहरी) | పట్టణం లేదా నగరం | no |
| `option.marital_status.married` | Married | शादीशुदा | పెళ్లయింది | no |
| `option.marital_status.unmarried` | Unmarried | अविवाहित | పెళ్లి కాలేదు | no |
| `option.marital_status.widowed` | Widowed | विधवा या विधुर | భర్త లేదా భార్య చనిపోయారు | no |
| `option.marital_status.divorced` | Divorced | तलाकशुदा | విడాకులు అయ్యాయి | no |
| `option.marital_status.separated` | Separated | पति/पत्नी से अलग रहते हैं | భర్త/భార్య నుంచి విడిగా ఉంటున్నారు | no |
| `option.marital_status.abandoned` | Abandoned | पति/पत्नी ने छोड़ दिया | భర్త/భార్య వదిలేశారు | no |
| `option.applying_for.self` | Yourself | अपने लिए | మీ కోసం | no |
| `option.applying_for.child` | Your child | अपने बच्चे के लिए | మీ పిల్లల కోసం | no |
| `option.applying_for.spouse` | Your spouse | पति या पत्नी के लिए | భర్త లేదా భార్య కోసం | no |
| `option.applying_for.parent` | Your parent | माता या पिता के लिए | తల్లి లేదా తండ్రి కోసం | no |
| `option.applying_for.other` | Someone else | किसी और के लिए | వేరే ఎవరికైనా | no |

## “What we understood about you”

| key | English | Hindi | Telugu | reviewed? |
|---|---|---|---|---|
| `panel.heading` | What we understood about you | हमने आपके बारे में क्या समझा | మీ గురించి మేము అర్థం చేసుకున్నది | no |
| `panel.intro` | Check these details. Fix anything that's wrong, then update your results. | ये जानकारी जाँच लें। कुछ गलत हो तो ठीक करें, फिर नतीजे अपडेट करें। | ఈ వివరాలు సరిచూసుకోండి. ఏదైనా తప్పుంటే సరిచేసి, ఫలితాలు అప్‌డేట్ చేయండి. | no |
| `panel.empty` | We couldn't pick out any details from your description yet. Add one below. | आपकी बात से अभी कोई जानकारी नहीं निकल पाई। नीचे से कोई जानकारी जोड़ें। | మీరు చెప్పిన దాని నుంచి ఇంకా ఏ వివరమూ తీసుకోలేకపోయాం. కింద ఒక వివరం జోడించండి. | no |
| `panel.addLabel` | Add a detail | कोई जानकारी जोड़ें | ఒక వివరం జోడించండి | no |
| `panel.addChooseAria` | Choose a detail to add | जोड़ने के लिए जानकारी चुनें | జోడించాల్సిన వివరం ఎంచుకోండి | no |
| `panel.addChoose` | Choose… | चुनें… | ఎంచుకోండి… | no |
| `panel.add` | Add | जोड़ें | జోడించండి | no |
| `panel.addAria` | Add this detail | यह जानकारी जोड़ें | ఈ వివరం జోడించండి | no |
| `panel.updateAria` | Update results with your changes | अपने बदलावों के साथ नतीजे अपडेट करें | మీ మార్పులతో ఫలితాలు అప్‌డేట్ చేయండి | no |
| `panel.updatingButton` | Updating… | अपडेट हो रहा है… | అప్‌డేట్ అవుతోంది… | no |
| `panel.updating` | Updating your results… | आपके नतीजे अपडेट हो रहे हैं… | మీ ఫలితాలు అప్‌డేట్ అవుతున్నాయి… | no |
| `panel.noChanges` | No changes yet. | अभी कोई बदलाव नहीं। | ఇంకా మార్పులేమీ లేవు. | no |
| `panel.changes.one` | {n} change ready to send. | {n} बदलाव भेजने के लिए तैयार है। | {n} మార్పు పంపడానికి సిద్ధంగా ఉంది. | no |
| `panel.changes.many` | {n} changes ready to send. | {n} बदलाव भेजने के लिए तैयार हैं। | {n} మార్పులు పంపడానికి సిద్ధంగా ఉన్నాయి. | no |
| `row.undo` | Undo | वापस लें | వెనక్కి తీసుకోండి | no |
| `row.undoAria` | Undo change to {label} | {label} में किया बदलाव वापस लें | {label}: మార్పు వెనక్కి తీసుకోండి | no |
| `row.edit` | Edit | बदलें | మార్చండి | no |
| `row.editAria` | Edit {label} | {label} बदलें | {label} మార్చండి | no |
| `row.remove` | Remove | हटाएँ | తీసివేయండి | no |
| `row.removeAria` | Remove {label} | {label} हटाएँ | {label} తీసివేయండి | no |
| `row.stageLocked` | This can't be removed while a school class is given; edit it instead. | जब तक स्कूल की कक्षा दी हुई है, इसे हटाया नहीं जा सकता; इसकी जगह इसे बदलें। | స్కూల్ తరగతి ఇచ్చి ఉన్నంత వరకు దీన్ని తీసివేయలేరు; బదులుగా దీన్ని మార్చండి. | no |
| `mark.willRemove` | Will be removed when you update your results | नतीजे अपडेट करने पर यह हट जाएगा | ఫలితాలు అప్‌డేట్ చేసినప్పుడు ఇది తీసివేయబడుతుంది | no |
| `mark.changed` | Changed. Update your results to use it | बदल दिया गया। इसे लागू करने के लिए नतीजे अपडेट करें | మార్చారు. దీన్ని వాడాలంటే ఫలితాలు అప్‌డేట్ చేయండి | no |
| `mark.removed` | You removed this | आपने इसे हटा दिया | మీరు దీన్ని తీసివేశారు | no |
| `mark.toldUs` | You told us | आपने बताया | మీరు చెప్పారు | no |
| `mark.derived` | Worked out from your date of birth | आपकी जन्म तिथि से निकाला गया | మీ పుట్టిన తేదీ నుంచి లెక్కించాం | no |
| `mark.fromWords` | From your words | आपके शब्दों से | మీ మాటల నుంచి | no |
| `editor.done` | Done | हो गया | అయింది | no |
| `editor.doneAria` | Done editing {label} | {label} बदलना पूरा हुआ | {label} మార్చడం పూర్తయింది | no |
| `editor.cancel` | Cancel | रद्द करें | రద్దు చేయండి | no |
| `editor.cancelAria` | Cancel editing {label} | {label} बदलना रद्द करें | {label} మార్చడం రద్దు చేయండి | no |
| `validate.textEmpty` | Type something, or use Remove instead. | कुछ लिखें, या फिर ‘हटाएँ’ दबाएँ। | ఏదైనా రాయండి, లేదా ‘తీసివేయండి’ నొక్కండి. | no |
| `validate.textLong` | Use at most {max} characters. | ज़्यादा से ज़्यादा {max} अक्षर लिखें। | {max} అక్షరాలకు మించకుండా రాయండి. | no |
| `validate.option` | Choose one of the options. | दिए गए विकल्पों में से एक चुनें। | ఇచ్చిన వాటిలో ఒకటి ఎంచుకోండి. | no |
| `validate.yesNo` | Choose Yes or No. | हाँ या नहीं चुनें। | అవును లేదా కాదు ఎంచుకోండి. | no |
| `validate.whole` | Enter a whole number. | पूरी संख्या लिखें, दशमलव के बिना। | పూర్ణ సంఖ్య రాయండి, దశాంశం లేకుండా. | no |
| `validate.number` | Enter a number. | कोई संख्या लिखें। | ఒక సంఖ్య రాయండి. | no |
| `validate.range` | Enter a number from {min} to {max}. | {min} से {max} के बीच की संख्या लिखें। | {min} నుంచి {max} మధ్య సంఖ్య రాయండి. | no |

## The follow-up question

| key | English | Hindi | Telugu | reviewed? |
|---|---|---|---|---|
| `clarify.round` | Question {round} of {total} | सवाल {round} (कुल {total} में से) | ప్రశ్న {round} (మొత్తం {total}లో) | no |
| `clarify.sendAria` | Send your answer and update results | अपना जवाब भेजें और नतीजे अपडेट करें | మీ జవాబు పంపి ఫలితాలు అప్‌డేట్ చేయండి | no |
| `clarify.skip` | Skip | छोड़ें | దాటవేయండి | no |
| `clarify.skipAria` | Skip, and stop asking questions | छोड़ें, और आगे सवाल न पूछें | దాటవేయండి, ఇక ప్రశ్నలు అడగొద్దు | no |
| `clarify.note` | Your answer is added to what you told us, and the results below are checked again. | आपका जवाब आपकी बताई बातों में जोड़ दिया जाएगा, और नीचे के नतीजे फिर से जाँचे जाएँगे। | మీ జవాబు మీరు ఇంతకుముందు చెప్పిన వివరాలకు జోడించబడుతుంది, కింద ఉన్న ఫలితాలు మళ్లీ తనిఖీ అవుతాయి. | no |
| `income.legend` | Whose income is this? | यह किसकी आय है? | ఇది ఎవరి ఆదాయం? | no |
| `income.family` | Whole family's yearly income | पूरे परिवार की सालाना आय | మొత్తం కుటుంబ వార్షిక ఆదాయం | no |
| `income.individual` | Only my own yearly income | सिर्फ़ मेरी अपनी सालाना आय | నా ఒక్కరి వార్షిక ఆదాయం మాత్రమే | no |

## Backend: the notice (`backend/app/main.py`, `NOTICE`)

Shown when the person names a scheme the corpus doesn't have. Tamil and
Bengali get the English text.

| key | English | Hindi | Telugu | reviewed? |
|---|---|---|---|---|
| `backend.notice` | We couldn't find a scheme called {name}. Here are schemes that may fit your situation. | {name} नाम की कोई योजना हमें नहीं मिली। नीचे कुछ योजनाएँ दी गई हैं जो आपकी स्थिति में काम आ सकती हैं। | {name} అనే పథకం మాకు దొరకలేదు. మీ పరిస్థితికి సరిపోయే కొన్ని పథకాలు కింద ఇచ్చాం. | no |

## Backend: the limits (`backend/app/limits.py`, `MESSAGES`)

The "detail" of a refused /match (busy, too many searches from one
connection in a minute or a day, the whole service's daily cap). The page
shows its own `error.busy.*`, `error.rateMinute.*`, `error.rateDay.*` and
`error.dailyCap.*` strings instead; these are for any other client. Tamil
and Bengali get the English text.

| key | English | Hindi | Telugu | reviewed? |
|---|---|---|---|---|
| `backend.limits.busy` | The server is busy with other searches. Please try again in a minute. | सर्वर अभी दूसरी खोजों में व्यस्त है। कृपया एक मिनट बाद फिर कोशिश करें। | సర్వర్ ఇప్పుడు వేరే శోధనలతో బిజీగా ఉంది. దయచేసి ఒక నిమిషం తర్వాత మళ్లీ ప్రయత్నించండి. | no |
| `backend.limits.minute` | Too many searches from your connection in the last minute. Please wait a minute and try again. | पिछले एक मिनट में आपके कनेक्शन से बहुत ज़्यादा खोजें हुईं। कृपया एक मिनट रुककर फिर कोशिश करें। | గత నిమిషంలో మీ కనెక్షన్ నుంచి చాలా ఎక్కువ శోధనలు వచ్చాయి. దయచేసి ఒక నిమిషం ఆగి మళ్లీ ప్రయత్నించండి. | no |
| `backend.limits.day` | You have reached today's limit of searches from your connection. Please try again tomorrow. | आपके कनेक्शन से आज की खोजों की सीमा पूरी हो गई है। कृपया कल फिर कोशिश करें। | మీ కనెక్షన్ నుంచి ఈ రోజు శోధనల పరిమితి పూర్తయింది. దయచేసి రేపు మళ్లీ ప్రయత్నించండి. | no |
| `backend.limits.cap` | Today's new searches are used up on this free service. Please try again tomorrow. | इस मुफ़्त सेवा पर आज की नई खोजें पूरी हो गई हैं। कृपया कल फिर कोशिश करें। | ఈ ఉచిత సేవలో ఈ రోజు కొత్త శోధనలు అయిపోయాయి. దయచేసి రేపు మళ్లీ ప్రయత్నించండి. | no |
