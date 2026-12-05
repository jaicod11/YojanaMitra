/**
 * Everything the UI says, in English, Hindi and Telugu, and t() to look it up.
 *
 * - `en` is the source: its keys are the only keys, and its {placeholders}
 *   are the params t() requires. `hi` and `te` are typed against it, so a
 *   key missing from either, or a key t() is called with that doesn't exist,
 *   is a TypeScript error, not a blank on screen.
 * - Field labels are keyed by the field list in profile-fields.ts
 *   (`field.<name>`), option labels by its option lists
 *   (`option.<field>.<value>`), and the matcher's own condition names by
 *   checks.ts (`check.<name>`). A field added there without a label here
 *   fails the typecheck.
 * - The income question's legend and button labels come from
 *   income-basis.json, which also holds the words those buttons put in the
 *   answer. Only the labels are read here; the words, which the matcher
 *   reads, stay in income-basis.ts.
 * - Never translated: scheme names, the scheme's own text (rules, cited
 *   clauses, conditions, documents: the corpus is English) and the person's
 *   own words. Those are marked with their own `lang` where they are shown.
 *
 * Every hi and te string is listed for review in docs/TRANSLATIONS_REVIEW.md;
 * src/lib/i18n.test.ts checks the list is complete and current.
 */
import {
  createContext,
  createElement,
  useContext,
  useEffect,
  useSyncExternalStore,
  type ReactNode,
} from "react";

import incomeBasis from "./income-basis.json";
import type { CheckOnlyField } from "./checks";
import type { OptionKey, ProfileField } from "./profile-fields";
import type { LanguageCode } from "./scheme-matches";

export type Locale = LanguageCode;
export const LOCALES: readonly Locale[] = ["en", "hi", "te"];

/** Each language's name in its own script, for the language selector. */
export const LANGUAGE_NAMES: Record<Locale, string> = { en: "English", hi: "हिंदी", te: "తెలుగు" };

type RequiredKey = `field.${ProfileField}` | OptionKey | `check.${CheckOnlyField}`;
type Catalogue = { readonly [K in RequiredKey]: string } & { readonly [key: string]: string };

const income = incomeBasis.languages;

const en = {
  // Page and header
  "page.title": "YojanaMitra — Find government schemes for you",
  "header.tagline": "Government schemes, made simpler",
  "header.chooseLanguage": "Choose language",
  "language.en": "English",
  "language.hi": "Hindi",
  "language.te": "Telugu",

  // Shared actions
  "action.tryAgain": "Try again",
  "action.startOver": "Start over",
  "action.goHome": "Go home",
  "action.updateResults": "Update results",

  // Input screen
  "input.trust": "Trusted guidance, in your language",
  "input.heading": "Find the right government support for you.",
  "input.intro":
    "Tell us about your work, family, income, or needs in your own words. We’ll help identify schemes that may fit.",
  "input.label": "Describe your situation in a few sentences",
  "input.placeholder":
    "For example: I am a farmer in Andhra Pradesh with 2 acres of land. My daughter is studying in Class 11.",
  // Voice input (dictation.ts): the mic, its status, its errors
  "speech.start": "Start voice input",
  "speech.stop": "Stop voice input",
  "speech.listening": "Listening… speak now",
  "speech.stopped": "Stopped listening. Check the text, then send it yourself.",
  "speech.privacy":
    "Your browser’s maker turns your speech into text (Google in Chrome, Apple in Safari). YojanaMitra records nothing: the text only appears here, for you to check and send yourself.",
  "speech.numberHint":
    "Please type the number in digits (for example 52): a number in words can’t be read.",
  "speech.error.permission":
    "The microphone is blocked. Allow it for this site in your browser’s settings, then try again.",
  "speech.error.noSpeech": "We didn’t hear anything. Check your microphone and try again.",
  "speech.error.audioCapture": "No microphone was found, or another app is using it.",
  "speech.error.network":
    "Voice input needs the internet: your browser sends the sound to its speech service. Check your connection and try again.",
  "speech.error.language":
    "This browser can’t take voice input in this language. Please type instead.",
  "speech.error.other": "Voice input stopped because of an error. Try again, or type instead.",
  "input.privacy": "Do not include Aadhaar numbers or bank details.",
  "input.submit": "Find schemes",

  // Loading
  "loading.heading": "Understanding your situation...",
  "loading.body": "We’re checking your details against relevant schemes.",
  "loading.slow": "Still checking — this can take up to a minute.",
  "loading.startingUp":
    "The server is starting up. The first search after a restart can take a minute or two longer.",

  // Errors, one title and one message per kind (api.ts ApiErrorKind)
  "error.network.title": "We can’t reach the server",
  "error.network.body":
    "We couldn't reach the YojanaMitra server. It may be offline, or your connection may have dropped.",
  "error.timeout.title": "This is taking too long",
  "error.timeout.body":
    "The server did not answer within {seconds} seconds. It may be busy; please try again.",
  "error.http.title": "The server ran into a problem",
  "error.http.body": "Something went wrong. Please try again.",
  "error.response.title": "Something went wrong",
  "error.response.body": "The server sent a response we couldn't read.",
  "error.config.title": "The app isn’t connected to a server",
  "error.config.body": "This app is not connected to a server: VITE_API_BASE_URL is not set.",
  "error.busy.title": "The server is busy",
  "error.busy.body": "Other searches are running right now. Please try again in a minute.",
  "error.rateMinute.title": "Too many searches",
  "error.rateMinute.body":
    "Several searches came from your connection in the last minute. Please wait a minute and try again.",
  "error.rateDay.title": "Today’s limit is reached",
  "error.rateDay.body":
    "Your connection has reached today’s limit of searches. Please try again tomorrow.",
  "error.dailyCap.title": "Today’s new searches are used up",
  "error.dailyCap.body":
    "This free service can answer only a limited number of new searches each day, and today’s are used up. Please try again tomorrow.",
  "error.serverSaid": "The server said:",
  "error.code": "Error code {status}",
  "error.staleResults": "The results below are from before your latest change.",

  // The app shell (__root.tsx)
  "root.notFound.title": "Page not found",
  "root.notFound.body": "The page you're looking for doesn't exist or has been moved.",
  "root.error.title": "This page didn't load",
  "root.error.body": "Something went wrong on our end. You can try refreshing or head back home.",

  // Results
  "results.kicker": "Your matches",
  "results.heading": "Schemes worth exploring",
  "results.found": "{n} potential matches found",
  "results.count.eligible": "{n} eligible",
  "results.count.needs_checking": "{n} needs checking",
  "results.count.not_eligible": "{n} not eligible",
  "results.updating": "Updating your results...",
  "results.none.title": "No schemes found for this description",
  "results.none.body":
    "Try describing your work, state, age, income or family in a little more detail.",
  "results.disclaimer":
    "Eligibility is based on the information you shared. Please confirm final requirements on the official scheme website before applying.",
  "results.searchAgain": "Search again to get results in {language}",
  "results.searchAgain.button": "Search again",

  // A scheme's card
  "status.eligible": "Eligible",
  "status.needs_checking": "Needs checking",
  "status.not_eligible": "Not eligible",
  "level.central": "Central",
  "level.state": "State",
  "card.apply": "View & apply on myScheme (official site)",
  "card.dependents": "This scheme also has conditions about dependents — check the official page.",
  "card.checks": "How we checked this ({n})",
  "card.caveats": "Conditions to check ({n})",
  "card.extra": "Also noted for this scheme ({n})",
  "card.rule": "See the exact eligibility rule",
  "card.documents": "Documents you may need",
  "card.date": "Scheme details as of {date} (myScheme)",
  "card.noDate": "Scheme details date not available (myScheme)",
  // Listen (read-aloud.ts)
  "listen.start": "Listen",
  "listen.stop": "Stop",
  "listen.startAria": "Listen to this scheme’s result",
  "listen.stopAria": "Stop reading this scheme’s result",
  "note.notVerbatim": "(our reading of the scheme text — verify on the official page)",

  // "How we checked this"
  "outcome.pass": "Passed",
  "outcome.fail": "Doesn't match",
  "outcome.unknown": "Couldn't check",
  "check.youSaid": "You said: {value}",
  "check.youDidntSay": "You didn't say.",
  "check.ruleLabel": "The scheme's rule: ",
  "check.noRuleText": "From the scheme's details; its text has no sentence for this.",
  "check.notDecisive": "This alone doesn't decide the result.",
  "check.income": "Income per year",
  "check.land": "Land",
  "check.category": "Caste, minority or disability category",
  "check.not_availing_other_scheme": "Not already getting a similar benefit",
  "check.no_checkable_rules": "This scheme's rules couldn't be checked automatically",
  "check.nothing_about_you": "Nothing about you could be checked automatically",
  "check.registration_gate": "This scheme's own conditions, beyond board registration",
  "check.other_condition": "Something you said may bear on a condition we couldn't check",
  "check.stricter_limit": "A stricter limit in the scheme's own text",

  // Values as they are shown
  "value.notGiven": "Not given",
  "value.yes": "Yes",
  "value.no": "No",
  "value.perYear": "{amount} a year",
  "value.acre.one": "{n} acre",
  "value.acre.many": "{n} acres",
  "value.year.one": "{n} year",
  "value.year.many": "{n} years",
  "value.class": "Class {n}",
  "value.minority": "Religious minority: {value}",
  "value.disability": "Disability: {n}%",

  // Profile fields (profile-fields.ts PROFILE_FIELDS)
  "field.occupation": "Work",
  "field.state": "State",
  "field.age": "Age",
  "field.gender": "Gender",
  "field.annual_income_inr": "Income per year (₹)",
  "field.land_acres": "Land (acres)",
  "field.caste_category": "Caste category",
  "field.family": "Family",
  "field.education_class": "School class",
  "field.education_stage": "Level of study",
  "field.residence": "Village or town",
  "field.marital_status": "Marital status",
  "field.disability_percent": "Disability (%)",
  "field.is_minority": "Religious minority",
  "field.bpl_household": "Below poverty line (BPL)",
  "field.registered_construction_worker": "Registered with a construction workers' board",
  "field.prior_benefit_schemes": "Schemes you already get",
  "field.applying_for": "Asking for",

  // Option labels (profile-fields.ts LABELLED_OPTIONS)
  "option.gender.female": "Female",
  "option.gender.male": "Male",
  "option.gender.transgender": "Transgender",
  "option.caste_category.SC": "Scheduled Caste (SC)",
  "option.caste_category.ST": "Scheduled Tribe (ST)",
  "option.caste_category.OBC": "Other Backward Class (OBC)",
  "option.caste_category.EWS": "Economically Weaker Section (EWS)",
  "option.caste_category.General": "General",
  "option.education_stage.school": "School (class 1–10)",
  "option.education_stage.higher_secondary": "Class 11–12",
  "option.education_stage.diploma": "Diploma, ITI or polytechnic",
  "option.education_stage.undergraduate": "Undergraduate degree",
  "option.education_stage.postgraduate": "Postgraduate",
  "option.education_stage.doctoral": "PhD or doctoral",
  "option.residence.rural": "Village (rural)",
  "option.residence.urban": "Town or city (urban)",
  "option.marital_status.married": "Married",
  "option.marital_status.unmarried": "Unmarried",
  "option.marital_status.widowed": "Widowed",
  "option.marital_status.divorced": "Divorced",
  "option.marital_status.separated": "Separated",
  "option.marital_status.abandoned": "Abandoned",
  "option.applying_for.self": "Yourself",
  "option.applying_for.child": "Your child",
  "option.applying_for.spouse": "Your spouse",
  "option.applying_for.parent": "Your parent",
  "option.applying_for.other": "Someone else",

  // "What we understood about you"
  "panel.heading": "What we understood about you",
  "panel.intro": "Check these details. Fix anything that's wrong, then update your results.",
  "panel.empty": "We couldn't pick out any details from your description yet. Add one below.",
  "panel.addLabel": "Add a detail",
  "panel.addChooseAria": "Choose a detail to add",
  "panel.addChoose": "Choose…",
  "panel.add": "Add",
  "panel.addAria": "Add this detail",
  "panel.updateAria": "Update results with your changes",
  "panel.updatingButton": "Updating…",
  "panel.updating": "Updating your results…",
  "panel.noChanges": "No changes yet.",
  "panel.changes.one": "{n} change ready to send.",
  "panel.changes.many": "{n} changes ready to send.",
  "row.undo": "Undo",
  "row.undoAria": "Undo change to {label}",
  "row.edit": "Edit",
  "row.editAria": "Edit {label}",
  "row.remove": "Remove",
  "row.removeAria": "Remove {label}",
  "row.stageLocked": "This can't be removed while a school class is given; edit it instead.",
  "mark.willRemove": "Will be removed when you update your results",
  "mark.changed": "Changed. Update your results to use it",
  "mark.removed": "You removed this",
  "mark.toldUs": "You told us",
  "mark.derived": "Worked out from your date of birth",
  "mark.fromWords": "From your words",
  "editor.done": "Done",
  "editor.doneAria": "Done editing {label}",
  "editor.cancel": "Cancel",
  "editor.cancelAria": "Cancel editing {label}",
  "validate.textEmpty": "Type something, or use Remove instead.",
  "validate.textLong": "Use at most {max} characters.",
  "validate.option": "Choose one of the options.",
  "validate.yesNo": "Choose Yes or No.",
  "validate.whole": "Enter a whole number.",
  "validate.number": "Enter a number.",
  "validate.range": "Enter a number from {min} to {max}.",

  // The follow-up question
  "clarify.round": "Question {round} of {total}",
  "clarify.sendAria": "Send your answer and update results",
  "clarify.skip": "Skip",
  "clarify.skipAria": "Skip, and stop asking questions",
  "clarify.note":
    "Your answer is added to what you told us, and the results below are checked again.",
  "income.legend": income.en.legend,
  "income.family": income.en.family.label,
  "income.individual": income.en.individual.label,
} as const satisfies Catalogue;

export type MessageKey = keyof typeof en;
/** A whole translation: every key, nothing else. */
export type Translation = { readonly [K in MessageKey]: string };

const hi: Translation = {
  "page.title": "YojanaMitra — आपके लिए सरकारी योजनाएँ खोजें",
  "header.tagline": "सरकारी योजनाएँ, आसान भाषा में",
  "header.chooseLanguage": "भाषा चुनें",
  "language.en": "अंग्रेज़ी",
  "language.hi": "हिंदी",
  "language.te": "तेलुगु",

  "action.tryAgain": "फिर से कोशिश करें",
  "action.startOver": "शुरू से करें",
  "action.goHome": "मुख्य पेज पर जाएँ",
  "action.updateResults": "नतीजे अपडेट करें",

  "input.trust": "भरोसेमंद जानकारी, आपकी अपनी भाषा में",
  "input.heading": "अपने लिए सही सरकारी मदद ढूँढें।",
  "input.intro":
    "अपने काम, परिवार, आमदनी या ज़रूरतों के बारे में अपने शब्दों में बताइए। हम ऐसी योजनाएँ ढूँढने में मदद करेंगे जो आपके काम आ सकती हैं।",
  "input.label": "कुछ वाक्यों में अपनी स्थिति बताइए",
  "input.placeholder":
    "जैसे: मैं आंध्र प्रदेश का किसान हूँ, मेरे पास 2 एकड़ ज़मीन है। मेरी बेटी 11वीं कक्षा में पढ़ती है।",
  "speech.start": "बोलकर लिखना शुरू करें",
  "speech.stop": "बोलकर लिखना बंद करें",
  "speech.listening": "सुन रहे हैं… अब बोलिए",
  "speech.stopped": "सुनना बंद हुआ। लिखा हुआ जाँच लें, फिर खुद भेजें।",
  "speech.privacy":
    "आपकी आवाज़ को लिखे हुए शब्दों में आपके ब्राउज़र की कंपनी बदलती है (Chrome में Google, Safari में Apple)। YojanaMitra कुछ रिकॉर्ड नहीं करता: लिखा हुआ सिर्फ़ यहाँ दिखता है, ताकि आप उसे जाँचकर खुद भेजें।",
  "speech.numberHint":
    "कृपया संख्या अंकों में लिखिए (जैसे 52): शब्दों में लिखी संख्या पढ़ी नहीं जा सकती।",
  "speech.error.permission":
    "माइक्रोफ़ोन की अनुमति नहीं है। ब्राउज़र की सेटिंग में इस साइट के लिए माइक्रोफ़ोन चालू करें, फिर दोबारा कोशिश करें।",
  "speech.error.noSpeech": "कुछ सुनाई नहीं दिया। माइक्रोफ़ोन जाँचें और फिर कोशिश करें।",
  "speech.error.audioCapture": "कोई माइक्रोफ़ोन नहीं मिला, या कोई दूसरा ऐप उसे इस्तेमाल कर रहा है।",
  "speech.error.network":
    "बोलकर लिखने के लिए इंटरनेट चाहिए: ब्राउज़र आवाज़ को अपनी सेवा तक भेजता है। कनेक्शन जाँचें और फिर कोशिश करें।",
  "speech.error.language": "यह ब्राउज़र इस भाषा में बोलकर लिखना नहीं ले सकता। कृपया टाइप करें।",
  "speech.error.other": "किसी गड़बड़ी से बोलकर लिखना रुक गया। फिर कोशिश करें, या टाइप करें।",
  "input.privacy": "आधार नंबर या बैंक की जानकारी न लिखें।",
  "input.submit": "योजनाएँ खोजें",

  "loading.heading": "आपकी स्थिति समझ रहे हैं...",
  "loading.body": "हम आपकी जानकारी को संबंधित योजनाओं से मिला रहे हैं।",
  "loading.slow": "अभी जाँच चल रही है — इसमें एक मिनट तक लग सकता है।",
  "loading.startingUp":
    "सर्वर शुरू हो रहा है। दोबारा शुरू होने के बाद पहली खोज में एक-दो मिनट ज़्यादा लग सकते हैं।",

  "error.network.title": "सर्वर से संपर्क नहीं हो पा रहा",
  "error.network.body":
    "YojanaMitra के सर्वर से संपर्क नहीं हो सका। हो सकता है सर्वर बंद हो, या आपका इंटरनेट कनेक्शन टूट गया हो।",
  "error.timeout.title": "इसमें बहुत ज़्यादा समय लग रहा है",
  "error.timeout.body":
    "सर्वर ने {seconds} सेकंड में जवाब नहीं दिया। शायद वह व्यस्त है; कृपया फिर से कोशिश करें।",
  "error.http.title": "सर्वर में कोई दिक्कत आ गई",
  "error.http.body": "कुछ गड़बड़ हो गई। कृपया फिर से कोशिश करें।",
  "error.response.title": "कुछ गड़बड़ हो गई",
  "error.response.body": "सर्वर से आया जवाब हम पढ़ नहीं पाए।",
  "error.config.title": "ऐप किसी सर्वर से जुड़ा नहीं है",
  "error.config.body": "यह ऐप किसी सर्वर से जुड़ा नहीं है: VITE_API_BASE_URL सेट नहीं है।",
  "error.busy.title": "सर्वर अभी व्यस्त है",
  "error.busy.body": "अभी दूसरी खोजें चल रही हैं। कृपया एक मिनट बाद फिर कोशिश करें।",
  "error.rateMinute.title": "बहुत ज़्यादा खोजें",
  "error.rateMinute.body":
    "पिछले एक मिनट में आपके कनेक्शन से कई खोजें हुईं। कृपया एक मिनट रुककर फिर कोशिश करें।",
  "error.rateDay.title": "आज की सीमा पूरी हो गई",
  "error.rateDay.body":
    "आपके कनेक्शन से आज की खोजों की सीमा पूरी हो गई है। कृपया कल फिर कोशिश करें।",
  "error.dailyCap.title": "आज की नई खोजें पूरी हो गईं",
  "error.dailyCap.body":
    "यह मुफ़्त सेवा हर दिन सीमित नई खोजों का ही जवाब दे सकती है, और आज की खोजें पूरी हो गई हैं। कृपया कल फिर कोशिश करें।",
  "error.serverSaid": "सर्वर का संदेश:",
  "error.code": "एरर कोड {status}",
  "error.staleResults": "नीचे दिए नतीजे आपके पिछले बदलाव से पहले के हैं।",

  "root.notFound.title": "पेज नहीं मिला",
  "root.notFound.body": "आप जो पेज ढूँढ रहे हैं, वह मौजूद नहीं है या कहीं और चला गया है।",
  "root.error.title": "यह पेज खुल नहीं पाया",
  "root.error.body":
    "हमारी तरफ़ से कुछ गड़बड़ हुई। पेज दोबारा खोलकर देखें, या मुख्य पेज पर लौट जाएँ।",

  "results.kicker": "आपके लिए योजनाएँ",
  "results.heading": "ये योजनाएँ देखने लायक हैं",
  "results.found": "मिलती-जुलती योजनाएँ: {n}",
  "results.count.eligible": "पात्र: {n}",
  "results.count.needs_checking": "जाँच ज़रूरी: {n}",
  "results.count.not_eligible": "पात्र नहीं: {n}",
  "results.updating": "आपके नतीजे अपडेट हो रहे हैं...",
  "results.none.title": "इस जानकारी से कोई योजना नहीं मिली",
  "results.none.body":
    "अपने काम, राज्य, उम्र, आमदनी या परिवार के बारे में थोड़ा और खुलकर बताकर देखें।",
  "results.disclaimer":
    "पात्रता आपकी दी हुई जानकारी पर आधारित है। आवेदन करने से पहले योजना की सरकारी वेबसाइट पर सारी शर्तें ज़रूर पक्की कर लें।",
  "results.searchAgain": "{language} में नतीजे पाने के लिए फिर से खोजें",
  "results.searchAgain.button": "फिर से खोजें",

  "status.eligible": "पात्र",
  "status.needs_checking": "जाँच ज़रूरी",
  "status.not_eligible": "पात्र नहीं",
  "level.central": "केंद्र",
  "level.state": "राज्य",
  "card.apply": "myScheme (सरकारी वेबसाइट) पर देखें और आवेदन करें",
  "card.dependents":
    "इस योजना में आप पर निर्भर परिवार वालों से जुड़ी शर्तें भी हैं — सरकारी पेज पर देख लें।",
  "card.checks": "हमने कैसे जाँचा ({n})",
  "card.caveats": "ये शर्तें जाँच लें ({n})",
  "card.extra": "इस योजना की और शर्तें ({n})",
  "card.rule": "पात्रता का असली नियम देखें",
  "card.documents": "ये कागज़ात लग सकते हैं",
  "card.date": "योजना की जानकारी {date} की है (myScheme)",
  "card.noDate": "योजना की जानकारी किस तारीख़ की है, पता नहीं (myScheme)",
  "listen.start": "सुनें",
  "listen.stop": "रोकें",
  "listen.startAria": "इस योजना का नतीजा सुनें",
  "listen.stopAria": "इस योजना का नतीजा पढ़ना रोकें",
  "note.notVerbatim": "(योजना के पाठ को हमने ऐसे समझा है — सरकारी पेज पर पक्का कर लें)",

  "outcome.pass": "मेल खाती है",
  "outcome.fail": "मेल नहीं खाती",
  "outcome.unknown": "जाँच नहीं हो सकी",
  "check.youSaid": "आपने बताया: {value}",
  "check.youDidntSay": "आपने यह नहीं बताया।",
  "check.ruleLabel": "योजना का नियम: ",
  "check.noRuleText": "यह योजना के ब्योरे से लिया गया है; उसके पाठ में इसके लिए कोई वाक्य नहीं है।",
  "check.notDecisive": "सिर्फ़ इससे नतीजा तय नहीं होता।",
  "check.income": "सालाना आमदनी",
  "check.land": "ज़मीन",
  "check.category": "जाति, अल्पसंख्यक या दिव्यांगता की श्रेणी",
  "check.not_availing_other_scheme": "ऐसा ही कोई लाभ पहले से न मिल रहा हो",
  "check.no_checkable_rules": "इस योजना के नियम अपने-आप नहीं जाँचे जा सके",
  "check.nothing_about_you": "आपकी कोई भी जानकारी अपने-आप नहीं जाँची जा सकी",
  "check.registration_gate": "बोर्ड में पंजीकरण के अलावा इस योजना की अपनी शर्तें",
  "check.other_condition": "आपकी बताई कोई बात ऐसी शर्त से जुड़ी हो सकती है जिसे हम जाँच नहीं पाए",
  "check.stricter_limit": "योजना के पाठ में दी गई ज़्यादा सख़्त सीमा",

  "value.notGiven": "नहीं बताया",
  "value.yes": "हाँ",
  "value.no": "नहीं",
  "value.perYear": "{amount} सालाना",
  "value.acre.one": "{n} एकड़",
  "value.acre.many": "{n} एकड़",
  "value.year.one": "{n} साल",
  "value.year.many": "{n} साल",
  "value.class": "कक्षा {n}",
  "value.minority": "धार्मिक अल्पसंख्यक: {value}",
  "value.disability": "दिव्यांगता: {n}%",

  "field.occupation": "काम",
  "field.state": "राज्य",
  "field.age": "उम्र",
  "field.gender": "लिंग",
  "field.annual_income_inr": "सालाना आमदनी (₹)",
  "field.land_acres": "ज़मीन (एकड़)",
  "field.caste_category": "जाति वर्ग",
  "field.family": "परिवार",
  "field.education_class": "स्कूल की कक्षा",
  "field.education_stage": "पढ़ाई का स्तर",
  "field.residence": "गाँव या शहर",
  "field.marital_status": "वैवाहिक स्थिति",
  "field.disability_percent": "दिव्यांगता (%)",
  "field.is_minority": "धार्मिक अल्पसंख्यक",
  "field.bpl_household": "गरीबी रेखा से नीचे (BPL)",
  "field.registered_construction_worker": "भवन निर्माण मज़दूर बोर्ड में पंजीकृत",
  "field.prior_benefit_schemes": "जिन योजनाओं का लाभ पहले से मिल रहा है",
  "field.applying_for": "किसके लिए",

  "option.gender.female": "महिला",
  "option.gender.male": "पुरुष",
  "option.gender.transgender": "ट्रांसजेंडर",
  "option.caste_category.SC": "अनुसूचित जाति (SC)",
  "option.caste_category.ST": "अनुसूचित जनजाति (ST)",
  "option.caste_category.OBC": "अन्य पिछड़ा वर्ग (OBC)",
  "option.caste_category.EWS": "आर्थिक रूप से कमज़ोर वर्ग (EWS)",
  "option.caste_category.General": "सामान्य",
  "option.education_stage.school": "स्कूल (कक्षा 1–10)",
  "option.education_stage.higher_secondary": "कक्षा 11–12",
  "option.education_stage.diploma": "डिप्लोमा, ITI या पॉलिटेक्निक",
  "option.education_stage.undergraduate": "ग्रेजुएशन (बीए, बीएससी, बीकॉम आदि)",
  "option.education_stage.postgraduate": "पोस्ट-ग्रेजुएशन (एमए, एमएससी आदि)",
  "option.education_stage.doctoral": "PhD या डॉक्टरेट",
  "option.residence.rural": "गाँव (ग्रामीण)",
  "option.residence.urban": "शहर या कस्बा (शहरी)",
  "option.marital_status.married": "शादीशुदा",
  "option.marital_status.unmarried": "अविवाहित",
  "option.marital_status.widowed": "विधवा या विधुर",
  "option.marital_status.divorced": "तलाकशुदा",
  "option.marital_status.separated": "पति/पत्नी से अलग रहते हैं",
  "option.marital_status.abandoned": "पति/पत्नी ने छोड़ दिया",
  "option.applying_for.self": "अपने लिए",
  "option.applying_for.child": "अपने बच्चे के लिए",
  "option.applying_for.spouse": "पति या पत्नी के लिए",
  "option.applying_for.parent": "माता या पिता के लिए",
  "option.applying_for.other": "किसी और के लिए",

  "panel.heading": "हमने आपके बारे में क्या समझा",
  "panel.intro": "ये जानकारी जाँच लें। कुछ गलत हो तो ठीक करें, फिर नतीजे अपडेट करें।",
  "panel.empty": "आपकी बात से अभी कोई जानकारी नहीं निकल पाई। नीचे से कोई जानकारी जोड़ें।",
  "panel.addLabel": "कोई जानकारी जोड़ें",
  "panel.addChooseAria": "जोड़ने के लिए जानकारी चुनें",
  "panel.addChoose": "चुनें…",
  "panel.add": "जोड़ें",
  "panel.addAria": "यह जानकारी जोड़ें",
  "panel.updateAria": "अपने बदलावों के साथ नतीजे अपडेट करें",
  "panel.updatingButton": "अपडेट हो रहा है…",
  "panel.updating": "आपके नतीजे अपडेट हो रहे हैं…",
  "panel.noChanges": "अभी कोई बदलाव नहीं।",
  "panel.changes.one": "{n} बदलाव भेजने के लिए तैयार है।",
  "panel.changes.many": "{n} बदलाव भेजने के लिए तैयार हैं।",
  "row.undo": "वापस लें",
  "row.undoAria": "{label} में किया बदलाव वापस लें",
  "row.edit": "बदलें",
  "row.editAria": "{label} बदलें",
  "row.remove": "हटाएँ",
  "row.removeAria": "{label} हटाएँ",
  "row.stageLocked": "जब तक स्कूल की कक्षा दी हुई है, इसे हटाया नहीं जा सकता; इसकी जगह इसे बदलें।",
  "mark.willRemove": "नतीजे अपडेट करने पर यह हट जाएगा",
  "mark.changed": "बदल दिया गया। इसे लागू करने के लिए नतीजे अपडेट करें",
  "mark.removed": "आपने इसे हटा दिया",
  "mark.toldUs": "आपने बताया",
  "mark.derived": "आपकी जन्म तिथि से निकाला गया",
  "mark.fromWords": "आपके शब्दों से",
  "editor.done": "हो गया",
  "editor.doneAria": "{label} बदलना पूरा हुआ",
  "editor.cancel": "रद्द करें",
  "editor.cancelAria": "{label} बदलना रद्द करें",
  "validate.textEmpty": "कुछ लिखें, या फिर ‘हटाएँ’ दबाएँ।",
  "validate.textLong": "ज़्यादा से ज़्यादा {max} अक्षर लिखें।",
  "validate.option": "दिए गए विकल्पों में से एक चुनें।",
  "validate.yesNo": "हाँ या नहीं चुनें।",
  "validate.whole": "पूरी संख्या लिखें, दशमलव के बिना।",
  "validate.number": "कोई संख्या लिखें।",
  "validate.range": "{min} से {max} के बीच की संख्या लिखें।",

  "clarify.round": "सवाल {round} (कुल {total} में से)",
  "clarify.sendAria": "अपना जवाब भेजें और नतीजे अपडेट करें",
  "clarify.skip": "छोड़ें",
  "clarify.skipAria": "छोड़ें, और आगे सवाल न पूछें",
  "clarify.note":
    "आपका जवाब आपकी बताई बातों में जोड़ दिया जाएगा, और नीचे के नतीजे फिर से जाँचे जाएँगे।",
  "income.legend": income.hi.legend,
  "income.family": income.hi.family.label,
  "income.individual": income.hi.individual.label,
};

const te: Translation = {
  "page.title": "YojanaMitra — మీకు సరిపోయే ప్రభుత్వ పథకాలు వెతకండి",
  "header.tagline": "ప్రభుత్వ పథకాలు, సులభంగా",
  "header.chooseLanguage": "భాష ఎంచుకోండి",
  "language.en": "ఇంగ్లీషు",
  "language.hi": "హిందీ",
  "language.te": "తెలుగు",

  "action.tryAgain": "మళ్లీ ప్రయత్నించండి",
  "action.startOver": "మొదటి నుంచి మొదలుపెట్టండి",
  "action.goHome": "హోమ్ పేజీకి వెళ్లండి",
  "action.updateResults": "ఫలితాలు అప్‌డేట్ చేయండి",

  "input.trust": "నమ్మకమైన సమాచారం, మీ భాషలోనే",
  "input.heading": "మీకు సరైన ప్రభుత్వ సహాయం వెతకండి.",
  "input.intro":
    "మీ పని, కుటుంబం, ఆదాయం లేదా అవసరాల గురించి మీ మాటల్లోనే చెప్పండి. మీకు సరిపోయే పథకాలను గుర్తించడంలో మేము సహాయం చేస్తాం.",
  "input.label": "మీ పరిస్థితిని కొన్ని వాక్యాల్లో చెప్పండి",
  "input.placeholder":
    "ఉదాహరణకు: నేను ఆంధ్రప్రదేశ్‌లో రైతును, నాకు 2 ఎకరాల భూమి ఉంది. నా కూతురు 11వ తరగతి చదువుతోంది.",
  "speech.start": "మాట్లాడి రాయడం మొదలుపెట్టండి",
  "speech.stop": "మాట్లాడి రాయడం ఆపండి",
  "speech.listening": "వింటున్నాం… ఇప్పుడు మాట్లాడండి",
  "speech.stopped": "వినడం ఆగింది. రాసినది సరిచూసుకుని, మీరే పంపండి.",
  "speech.privacy":
    "మీ మాటను అక్షరాలుగా మార్చేది మీ బ్రౌజర్ తయారీ సంస్థ (Chromeలో Google, Safariలో Apple). YojanaMitra ఏదీ రికార్డ్ చేయదు: రాసినది ఇక్కడ మాత్రమే కనిపిస్తుంది, మీరు సరిచూసుకుని మీరే పంపడానికి.",
  "speech.numberHint": "దయచేసి సంఖ్యను అంకెల్లో రాయండి (ఉదాహరణకు 52): మాటల్లో ఉన్న సంఖ్యను చదవలేం.",
  "speech.error.permission":
    "మైక్రోఫోన్‌కు అనుమతి లేదు. బ్రౌజర్ సెట్టింగ్స్‌లో ఈ సైట్‌కు మైక్రోఫోన్ అనుమతించి, మళ్లీ ప్రయత్నించండి.",
  "speech.error.noSpeech": "ఏమీ వినిపించలేదు. మైక్రోఫోన్ సరిచూసి మళ్లీ ప్రయత్నించండి.",
  "speech.error.audioCapture": "మైక్రోఫోన్ కనిపించలేదు, లేదా వేరే యాప్ దాన్ని వాడుతోంది.",
  "speech.error.network":
    "మాట్లాడి రాయడానికి ఇంటర్నెట్ కావాలి: బ్రౌజర్ మీ గొంతును తన సేవకు పంపుతుంది. కనెక్షన్ సరిచూసి మళ్లీ ప్రయత్నించండి.",
  "speech.error.language": "ఈ బ్రౌజర్ ఈ భాషలో మాట్లాడి రాయడాన్ని తీసుకోలేదు. దయచేసి టైప్ చేయండి.",
  "speech.error.other":
    "ఏదో లోపం వల్ల మాట్లాడి రాయడం ఆగిపోయింది. మళ్లీ ప్రయత్నించండి, లేదా టైప్ చేయండి.",
  "input.privacy": "ఆధార్ నంబర్ లేదా బ్యాంక్ వివరాలు రాయకండి.",
  "input.submit": "పథకాలు వెతకండి",

  "loading.heading": "మీ పరిస్థితిని అర్థం చేసుకుంటున్నాం...",
  "loading.body": "మీ వివరాలను సంబంధిత పథకాలతో సరిపోలుస్తున్నాం.",
  "loading.slow": "ఇంకా తనిఖీ చేస్తున్నాం — దీనికి ఒక నిమిషం వరకు పట్టవచ్చు.",
  "loading.startingUp":
    "సర్వర్ ప్రారంభమవుతోంది. మళ్లీ ప్రారంభమైన తర్వాత మొదటి శోధనకు ఒకటి రెండు నిమిషాలు ఎక్కువ పట్టవచ్చు.",

  "error.network.title": "సర్వర్‌ను చేరుకోలేకపోతున్నాం",
  "error.network.body":
    "YojanaMitra సర్వర్‌ను చేరుకోలేకపోయాం. సర్వర్ ఆగిపోయి ఉండవచ్చు, లేదా మీ ఇంటర్నెట్ కనెక్షన్ తెగిపోయి ఉండవచ్చు.",
  "error.timeout.title": "దీనికి చాలా సమయం పడుతోంది",
  "error.timeout.body":
    "సర్వర్ {seconds} సెకన్లలో జవాబు ఇవ్వలేదు. అది బిజీగా ఉండవచ్చు; దయచేసి మళ్లీ ప్రయత్నించండి.",
  "error.http.title": "సర్వర్‌లో సమస్య వచ్చింది",
  "error.http.body": "ఏదో పొరపాటు జరిగింది. దయచేసి మళ్లీ ప్రయత్నించండి.",
  "error.response.title": "ఏదో పొరపాటు జరిగింది",
  "error.response.body": "సర్వర్ పంపిన జవాబును మేము చదవలేకపోయాం.",
  "error.config.title": "యాప్ ఏ సర్వర్‌కూ కనెక్ట్ కాలేదు",
  "error.config.body": "ఈ యాప్ ఏ సర్వర్‌కూ కనెక్ట్ కాలేదు: VITE_API_BASE_URL సెట్ చేయలేదు.",
  "error.busy.title": "సర్వర్ బిజీగా ఉంది",
  "error.busy.body":
    "ఇప్పుడు వేరే శోధనలు జరుగుతున్నాయి. దయచేసి ఒక నిమిషం తర్వాత మళ్లీ ప్రయత్నించండి.",
  "error.rateMinute.title": "చాలా ఎక్కువ శోధనలు",
  "error.rateMinute.body":
    "గత నిమిషంలో మీ కనెక్షన్ నుంచి చాలా శోధనలు వచ్చాయి. దయచేసి ఒక నిమిషం ఆగి మళ్లీ ప్రయత్నించండి.",
  "error.rateDay.title": "ఈ రోజు పరిమితి పూర్తయింది",
  "error.rateDay.body":
    "మీ కనెక్షన్ నుంచి ఈ రోజు శోధనల పరిమితి పూర్తయింది. దయచేసి రేపు మళ్లీ ప్రయత్నించండి.",
  "error.dailyCap.title": "ఈ రోజు కొత్త శోధనలు అయిపోయాయి",
  "error.dailyCap.body":
    "ఈ ఉచిత సేవ రోజుకు పరిమిత సంఖ్యలో కొత్త శోధనలకే జవాబు ఇవ్వగలదు, ఈ రోజువి అయిపోయాయి. దయచేసి రేపు మళ్లీ ప్రయత్నించండి.",
  "error.serverSaid": "సర్వర్ సందేశం:",
  "error.code": "ఎర్రర్ కోడ్ {status}",
  "error.staleResults": "కింద ఉన్న ఫలితాలు మీ చివరి మార్పుకు ముందువి.",

  "root.notFound.title": "పేజీ దొరకలేదు",
  "root.notFound.body": "మీరు వెతుకుతున్న పేజీ లేదు, లేదా వేరే చోటికి మారింది.",
  "root.error.title": "ఈ పేజీ తెరుచుకోలేదు",
  "root.error.body":
    "మా వైపు ఏదో పొరపాటు జరిగింది. పేజీని మళ్లీ తెరిచి చూడండి, లేదా హోమ్ పేజీకి తిరిగి వెళ్లండి.",

  "results.kicker": "మీకు సరిపోయేవి",
  "results.heading": "చూడదగిన పథకాలు",
  "results.found": "దొరికిన పథకాలు: {n}",
  "results.count.eligible": "అర్హత ఉన్నవి: {n}",
  "results.count.needs_checking": "తనిఖీ అవసరం: {n}",
  "results.count.not_eligible": "అర్హత లేనివి: {n}",
  "results.updating": "మీ ఫలితాలు అప్‌డేట్ అవుతున్నాయి...",
  "results.none.title": "ఈ వివరాలకు ఏ పథకమూ దొరకలేదు",
  "results.none.body":
    "మీ పని, రాష్ట్రం, వయస్సు, ఆదాయం లేదా కుటుంబం గురించి ఇంకొంచెం వివరంగా చెప్పి చూడండి.",
  "results.disclaimer":
    "అర్హత మీరు ఇచ్చిన సమాచారం మీద ఆధారపడి ఉంది. దరఖాస్తు చేసే ముందు పథకం అధికారిక వెబ్‌సైట్‌లో అన్ని నిబంధనలు తప్పకుండా సరిచూసుకోండి.",
  "results.searchAgain": "{language}లో ఫలితాలు కావాలంటే మళ్లీ వెతకండి",
  "results.searchAgain.button": "మళ్లీ వెతకండి",

  "status.eligible": "అర్హత ఉంది",
  "status.needs_checking": "తనిఖీ అవసరం",
  "status.not_eligible": "అర్హత లేదు",
  "level.central": "కేంద్ర",
  "level.state": "రాష్ట్ర",
  "card.apply": "myScheme (అధికారిక సైట్)లో చూసి దరఖాస్తు చేయండి",
  "card.dependents":
    "ఈ పథకంలో మీ మీద ఆధారపడిన కుటుంబ సభ్యుల గురించి కూడా షరతులు ఉన్నాయి — అధికారిక పేజీలో చూడండి.",
  "card.checks": "మేము ఎలా తనిఖీ చేశాం ({n})",
  "card.caveats": "తనిఖీ చేయాల్సిన షరతులు ({n})",
  "card.extra": "ఈ పథకానికి ఇంకా ఉన్న షరతులు ({n})",
  "card.rule": "అర్హత అసలు నిబంధన చూడండి",
  "card.documents": "అవసరమయ్యే పత్రాలు",
  "card.date": "పథకం వివరాలు {date} నాటివి (myScheme)",
  "card.noDate": "పథకం వివరాలు ఏ తేదీవో తెలియదు (myScheme)",
  "listen.start": "వినండి",
  "listen.stop": "ఆపండి",
  "listen.startAria": "ఈ పథకం ఫలితాన్ని వినండి",
  "listen.stopAria": "ఈ పథకం ఫలితాన్ని చదవడం ఆపండి",
  "note.notVerbatim": "(పథకం పాఠాన్ని మేము ఇలా అర్థం చేసుకున్నాం — అధికారిక పేజీలో సరిచూసుకోండి)",

  "outcome.pass": "సరిపోయింది",
  "outcome.fail": "సరిపోలేదు",
  "outcome.unknown": "తనిఖీ చేయలేకపోయాం",
  "check.youSaid": "మీరు చెప్పింది: {value}",
  "check.youDidntSay": "మీరు ఇది చెప్పలేదు.",
  "check.ruleLabel": "పథకం నిబంధన: ",
  "check.noRuleText": "ఇది పథకం వివరాల నుంచి తీసుకున్నది; దాని పాఠంలో దీని గురించి వాక్యం లేదు.",
  "check.notDecisive": "దీని ఒక్కదానితోనే ఫలితం తేలదు.",
  "check.income": "సంవత్సర ఆదాయం",
  "check.land": "భూమి",
  "check.category": "కులం, మైనారిటీ లేదా వైకల్యం వర్గం",
  "check.not_availing_other_scheme": "ఇలాంటి ప్రయోజనం ఇప్పటికే పొందకపోవడం",
  "check.no_checkable_rules": "ఈ పథకం నిబంధనలను ఆటోమేటిక్‌గా తనిఖీ చేయలేకపోయాం",
  "check.nothing_about_you": "మీ గురించి ఏదీ ఆటోమేటిక్‌గా తనిఖీ చేయలేకపోయాం",
  "check.registration_gate": "బోర్డులో నమోదు కాకుండా, ఈ పథకానికి ఉన్న సొంత షరతులు",
  "check.other_condition":
    "మీరు చెప్పిన ఏదో విషయం, మేము తనిఖీ చేయలేని ఒక షరతుకు సంబంధించినది కావచ్చు",
  "check.stricter_limit": "పథకం పాఠంలోనే ఉన్న ఇంకా కఠినమైన పరిమితి",

  "value.notGiven": "చెప్పలేదు",
  "value.yes": "అవును",
  "value.no": "కాదు",
  "value.perYear": "సంవత్సరానికి {amount}",
  "value.acre.one": "{n} ఎకరం",
  "value.acre.many": "{n} ఎకరాలు",
  "value.year.one": "{n} సంవత్సరం",
  "value.year.many": "{n} సంవత్సరాలు",
  "value.class": "{n}వ తరగతి",
  "value.minority": "మత మైనారిటీ: {value}",
  "value.disability": "వైకల్యం: {n}%",

  "field.occupation": "పని",
  "field.state": "రాష్ట్రం",
  "field.age": "వయస్సు",
  "field.gender": "లింగం",
  "field.annual_income_inr": "సంవత్సర ఆదాయం (₹)",
  "field.land_acres": "భూమి (ఎకరాలు)",
  "field.caste_category": "కుల వర్గం",
  "field.family": "కుటుంబం",
  "field.education_class": "స్కూల్ తరగతి",
  "field.education_stage": "చదువు స్థాయి",
  "field.residence": "గ్రామం లేదా పట్టణం",
  "field.marital_status": "వివాహ స్థితి",
  "field.disability_percent": "వైకల్యం (%)",
  "field.is_minority": "మత మైనారిటీ",
  "field.bpl_household": "దారిద్ర్య రేఖకు దిగువ (BPL)",
  "field.registered_construction_worker": "భవన నిర్మాణ కార్మికుల బోర్డులో నమోదు",
  "field.prior_benefit_schemes": "ఇప్పటికే పొందుతున్న పథకాలు",
  "field.applying_for": "ఎవరి కోసం",

  "option.gender.female": "స్త్రీ",
  "option.gender.male": "పురుషుడు",
  "option.gender.transgender": "ట్రాన్స్‌జెండర్",
  "option.caste_category.SC": "షెడ్యూల్డ్ కులం (SC)",
  "option.caste_category.ST": "షెడ్యూల్డ్ తెగ (ST)",
  "option.caste_category.OBC": "వెనుకబడిన తరగతులు (BC/OBC)",
  "option.caste_category.EWS": "ఆర్థికంగా బలహీన వర్గం (EWS)",
  "option.caste_category.General": "జనరల్ (OC)",
  "option.education_stage.school": "స్కూల్ (1–10 తరగతి)",
  "option.education_stage.higher_secondary": "11–12 తరగతి (ఇంటర్)",
  "option.education_stage.diploma": "డిప్లొమా, ITI లేదా పాలిటెక్నిక్",
  "option.education_stage.undergraduate": "డిగ్రీ",
  "option.education_stage.postgraduate": "పీజీ (పోస్ట్ గ్రాడ్యుయేషన్)",
  "option.education_stage.doctoral": "PhD లేదా డాక్టరేట్",
  "option.residence.rural": "గ్రామం",
  "option.residence.urban": "పట్టణం లేదా నగరం",
  "option.marital_status.married": "పెళ్లయింది",
  "option.marital_status.unmarried": "పెళ్లి కాలేదు",
  "option.marital_status.widowed": "భర్త లేదా భార్య చనిపోయారు",
  "option.marital_status.divorced": "విడాకులు అయ్యాయి",
  "option.marital_status.separated": "భర్త/భార్య నుంచి విడిగా ఉంటున్నారు",
  "option.marital_status.abandoned": "భర్త/భార్య వదిలేశారు",
  "option.applying_for.self": "మీ కోసం",
  "option.applying_for.child": "మీ పిల్లల కోసం",
  "option.applying_for.spouse": "భర్త లేదా భార్య కోసం",
  "option.applying_for.parent": "తల్లి లేదా తండ్రి కోసం",
  "option.applying_for.other": "వేరే ఎవరికైనా",

  "panel.heading": "మీ గురించి మేము అర్థం చేసుకున్నది",
  "panel.intro": "ఈ వివరాలు సరిచూసుకోండి. ఏదైనా తప్పుంటే సరిచేసి, ఫలితాలు అప్‌డేట్ చేయండి.",
  "panel.empty": "మీరు చెప్పిన దాని నుంచి ఇంకా ఏ వివరమూ తీసుకోలేకపోయాం. కింద ఒక వివరం జోడించండి.",
  "panel.addLabel": "ఒక వివరం జోడించండి",
  "panel.addChooseAria": "జోడించాల్సిన వివరం ఎంచుకోండి",
  "panel.addChoose": "ఎంచుకోండి…",
  "panel.add": "జోడించండి",
  "panel.addAria": "ఈ వివరం జోడించండి",
  "panel.updateAria": "మీ మార్పులతో ఫలితాలు అప్‌డేట్ చేయండి",
  "panel.updatingButton": "అప్‌డేట్ అవుతోంది…",
  "panel.updating": "మీ ఫలితాలు అప్‌డేట్ అవుతున్నాయి…",
  "panel.noChanges": "ఇంకా మార్పులేమీ లేవు.",
  "panel.changes.one": "{n} మార్పు పంపడానికి సిద్ధంగా ఉంది.",
  "panel.changes.many": "{n} మార్పులు పంపడానికి సిద్ధంగా ఉన్నాయి.",
  "row.undo": "వెనక్కి తీసుకోండి",
  "row.undoAria": "{label}: మార్పు వెనక్కి తీసుకోండి",
  "row.edit": "మార్చండి",
  "row.editAria": "{label} మార్చండి",
  "row.remove": "తీసివేయండి",
  "row.removeAria": "{label} తీసివేయండి",
  "row.stageLocked": "స్కూల్ తరగతి ఇచ్చి ఉన్నంత వరకు దీన్ని తీసివేయలేరు; బదులుగా దీన్ని మార్చండి.",
  "mark.willRemove": "ఫలితాలు అప్‌డేట్ చేసినప్పుడు ఇది తీసివేయబడుతుంది",
  "mark.changed": "మార్చారు. దీన్ని వాడాలంటే ఫలితాలు అప్‌డేట్ చేయండి",
  "mark.removed": "మీరు దీన్ని తీసివేశారు",
  "mark.toldUs": "మీరు చెప్పారు",
  "mark.derived": "మీ పుట్టిన తేదీ నుంచి లెక్కించాం",
  "mark.fromWords": "మీ మాటల నుంచి",
  "editor.done": "అయింది",
  "editor.doneAria": "{label} మార్చడం పూర్తయింది",
  "editor.cancel": "రద్దు చేయండి",
  "editor.cancelAria": "{label} మార్చడం రద్దు చేయండి",
  "validate.textEmpty": "ఏదైనా రాయండి, లేదా ‘తీసివేయండి’ నొక్కండి.",
  "validate.textLong": "{max} అక్షరాలకు మించకుండా రాయండి.",
  "validate.option": "ఇచ్చిన వాటిలో ఒకటి ఎంచుకోండి.",
  "validate.yesNo": "అవును లేదా కాదు ఎంచుకోండి.",
  "validate.whole": "పూర్ణ సంఖ్య రాయండి, దశాంశం లేకుండా.",
  "validate.number": "ఒక సంఖ్య రాయండి.",
  "validate.range": "{min} నుంచి {max} మధ్య సంఖ్య రాయండి.",

  "clarify.round": "ప్రశ్న {round} (మొత్తం {total}లో)",
  "clarify.sendAria": "మీ జవాబు పంపి ఫలితాలు అప్‌డేట్ చేయండి",
  "clarify.skip": "దాటవేయండి",
  "clarify.skipAria": "దాటవేయండి, ఇక ప్రశ్నలు అడగొద్దు",
  "clarify.note":
    "మీ జవాబు మీరు ఇంతకుముందు చెప్పిన వివరాలకు జోడించబడుతుంది, కింద ఉన్న ఫలితాలు మళ్లీ తనిఖీ అవుతాయి.",
  "income.legend": income.te.legend,
  "income.family": income.te.family.label,
  "income.individual": income.te.individual.label,
};

export const MESSAGES: Record<Locale, Translation> = { en, hi, te };

// ---------------------------------------------------------------------------
// t()
// ---------------------------------------------------------------------------

/** The {names} in a message, as a union of string literal types. */
type Placeholders<S> = S extends `${string}{${infer P}}${infer Rest}`
  ? P | Placeholders<Rest>
  : never;
type ParamsOf<K extends MessageKey> = Placeholders<(typeof en)[K]>;
/** No second argument for a message without placeholders; otherwise an
 * object with exactly its placeholders. */
export type TArgs<K extends MessageKey> = [ParamsOf<K>] extends [never]
  ? []
  : [params: Record<ParamsOf<K>, string | number>];
export type T = <K extends MessageKey>(key: K, ...args: TArgs<K>) => string;

/** The message in `locale`, with its placeholders filled. A number is shown
 * in the Indian style with Latin digits (1,50,000), in every language. */
export function translate<K extends MessageKey>(locale: Locale, key: K, ...args: TArgs<K>): string {
  const template = MESSAGES[locale][key];
  const params: Record<string, string | number> = args[0] ?? {};
  return template.replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = params[name];
    if (value === undefined) return whole;
    return typeof value === "number" ? formatNumber(value) : value;
  });
}

/** translate() for one language. */
export function translator(locale: Locale): T {
  return (key, ...args) => translate(locale, key, ...args);
}

// ---------------------------------------------------------------------------
// Numbers and dates: display only, never a value sent to the API
// ---------------------------------------------------------------------------

// "en-IN" groups in lakhs and crores and always uses Latin digits, which is
// what forms and offices use in all three languages.
const INDIAN = new Intl.NumberFormat("en-IN");

/** 150000 → "1,50,000". */
export function formatNumber(value: number): string {
  return INDIAN.format(value);
}

/** 150000 → "₹1,50,000". */
export function formatMoney(value: number): string {
  return `₹${INDIAN.format(value)}`;
}

const DATE_LOCALES: Record<Locale, string> = {
  en: "en-GB",
  hi: "hi-IN-u-nu-latn",
  te: "te-IN-u-nu-latn",
};

/** "28 March 2024" (or its Hindi or Telugu month name, with Latin digits)
 * from the API's "2024-03-28", read as a calendar date so the day does not
 * shift with the viewer's time zone. null for no date; the text as it came
 * for one that doesn't parse. */
export function formatDate(value: string | null, locale: Locale): string | null {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString(DATE_LOCALES[locale], {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

// ---------------------------------------------------------------------------
// The UI language: one value for the whole page, set by the language selector
// ---------------------------------------------------------------------------

// Held here rather than in a component, so the app shell's own screens (404,
// error) can follow it too. Kept in memory only: never stored.
let uiLanguage: Locale = "en";
const listeners = new Set<() => void>();

export function getUiLanguage(): Locale {
  return uiLanguage;
}

export function setUiLanguage(locale: Locale): void {
  if (locale === uiLanguage) return;
  uiLanguage = locale;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** The UI language. The server renders English. */
export function useUiLanguage(): Locale {
  return useSyncExternalStore(subscribe, getUiLanguage, () => "en");
}

/** Keeps <html lang> and the page title in the UI language. */
export function useDocumentLanguage(locale: Locale): void {
  useEffect(() => {
    document.documentElement.lang = locale;
    document.title = translate(locale, "page.title");
  }, [locale]);
}

// ---------------------------------------------------------------------------
// React: the UI language, and the language the results on screen came in
// ---------------------------------------------------------------------------

type I18nValue = {
  /** The language labels are shown in. */
  locale: Locale;
  /** The language the results on screen were searched in: reasons, the
   * follow-up question and the person's own words are in it. */
  searchLocale: Locale;
};

const I18nContext = createContext<I18nValue>({ locale: "en", searchLocale: "en" });

export function I18nProvider({
  locale,
  searchLocale = locale,
  children,
}: {
  locale: Locale;
  searchLocale?: Locale;
  children?: ReactNode;
}) {
  return createElement(I18nContext.Provider, { value: { locale, searchLocale } }, children);
}

/** t() in the UI language, and both languages. English outside a provider. */
export function useI18n(): I18nValue & { t: T } {
  const value = useContext(I18nContext);
  return { ...value, t: translator(value.locale) };
}
