export type UiLang = "en" | "hinglish" | "hi" | "ta" | "mr";

export const UI_LANG_OPTIONS: { code: UiLang; label: string }[] = [
  { code: "en", label: "EN" },
  { code: "hinglish", label: "Hinglish" },
  { code: "hi", label: "हिंदी" },
  { code: "ta", label: "தமிழ்" },
  { code: "mr", label: "मराठी" },
];

export interface WorkerStrings {
  tabVoice: string;
  tabActions: string;
  tabStatus: string;
  tabTestDevice: string;
  startVoice: string;
  stopVoice: string;
  stopTalking: string;
  tapToStart: string;
  listeningHandsFree: string;
  speakingInterrupt: string;
  listeningToYou: string;
  noiseFilter: string;
  confirmAction: string;
  confirmBtn: string;
  cancelBtn: string;
  conversationTitle: string;
  manualsCount: string;
  snapBtn: string;
  sendBtn: string;
  inputPlaceholder: string;
  approvalsTitle: string;
  manualsTitle: string;
  shiftHandover: string;
  createHandoverBtn: string;
  startVoiceCta: string;
}

const STRINGS: Record<UiLang, WorkerStrings> = {
  en: {
    tabVoice: "Voice",
    tabActions: "Actions",
    tabStatus: "My Status",
    tabTestDevice: "Test Mic",
    startVoice: "Start Hands-Free Voice",
    stopVoice: "Stop Voice",
    stopTalking: "Stop Talking",
    tapToStart: "Tap Below to Start Voice",
    listeningHandsFree: "Listening Hands-Free...",
    speakingInterrupt: "Speaking — Talk anytime to interrupt",
    listeningToYou: "Listening to you...",
    noiseFilter: "Noise Filter",
    confirmAction: "Confirm Action",
    confirmBtn: "Confirm",
    cancelBtn: "Cancel",
    conversationTitle: "Conversation",
    manualsCount: "manuals",
    snapBtn: "Snap",
    sendBtn: "Send",
    inputPlaceholder: "Type question or snap photo...",
    approvalsTitle: "My Approvals & Completed Jobs",
    manualsTitle: "Manuals & Past Tickets Used",
    shiftHandover: "Shift Handover",
    createHandoverBtn: "Create Shift Handover Brief",
    startVoiceCta: "Start Voice for Spoken Steps & Actions",
  },
  hinglish: {
    tabVoice: "Awaaz",
    tabActions: "Kaam",
    tabStatus: "Meri Line",
    tabTestDevice: "Mic Check",
    startVoice: "Hands-Free Awaaz Shuru Karein",
    stopVoice: "Awaaz Band",
    stopTalking: "Bolna Roko",
    tapToStart: "Shuru Karne Ke Liye Neeche Dabayein",
    listeningHandsFree: "Sun raha hoon — boliye...",
    speakingInterrupt: "Bol raha hoon — beech mein tok sakte hain",
    listeningToYou: "Haan, boliye...",
    noiseFilter: "Shor Filter",
    confirmAction: "Kaam Pakka Karein",
    confirmBtn: "Haan, Pakka",
    cancelBtn: "Cancel",
    conversationTitle: "Baatcheet",
    manualsCount: "manuals",
    snapBtn: "Photo",
    sendBtn: "Bhejein",
    inputPlaceholder: "Sawal likhein ya photo lein...",
    approvalsTitle: "Mere Approvals & Poore Kaam",
    manualsTitle: "Manuals & Purane Tickets",
    shiftHandover: "Shift Handover",
    createHandoverBtn: "Shift Handover Brief Banayein",
    startVoiceCta: "Bolkar Steps Sunne Ke Liye Awaaz Shuru Karein",
  },
  hi: {
    tabVoice: "आवाज़",
    tabActions: "कार्य",
    tabStatus: "मेरी लाइन",
    tabTestDevice: "माइक जाँच",
    startVoice: "हैंड्स-फ्री आवाज़ शुरू करें",
    stopVoice: "आवाज़ बंद करें",
    stopTalking: "बोलना रोकें",
    tapToStart: "शुरू करने के लिए नीचे दबाएँ",
    listeningHandsFree: "सुन रहा हूँ — बोलिए...",
    speakingInterrupt: "बोल रहा हूँ — बीच में बोलकर रोक सकते हैं",
    listeningToYou: "जी, बोलिए...",
    noiseFilter: "शोर फ़िल्टर",
    confirmAction: "कार्य पक्का करें",
    confirmBtn: "हाँ, पक्का करें",
    cancelBtn: "रद्द करें",
    conversationTitle: "बातचीत",
    manualsCount: "मैनुअल",
    snapBtn: "फ़ोटो",
    sendBtn: "भेजें",
    inputPlaceholder: "सवाल लिखें या फ़ोटो लें...",
    approvalsTitle: "मेरी स्वीकृतियाँ और पूरे कार्य",
    manualsTitle: "मैनुअल और पुराने टिकट",
    shiftHandover: "शिफ्ट हैंडओवर",
    createHandoverBtn: "शिफ्ट हैंडओवर रिपोर्ट बनाएँ",
    startVoiceCta: "आवाज़ में कदम सुनने के लिए माइक शुरू करें",
  },
  ta: {
    tabVoice: "குரல்",
    tabActions: "செயல்கள்",
    tabStatus: "என் லைன்",
    tabTestDevice: "மைக் சோதனை",
    startVoice: "கை-இல்லா குரல் தொடங்கு",
    stopVoice: "குரல் நிறுத்து",
    stopTalking: "பேசுவதை நிறுத்து",
    tapToStart: "தொடங்க கீழே தட்டவும்",
    listeningHandsFree: "கேட்கிறேன் — பேசுங்கள்...",
    speakingInterrupt: "பேசுகிறேன் — இடையில் பேசலாம்",
    listeningToYou: "சொல்லுங்கள்...",
    noiseFilter: "சத்த வடிகட்டி",
    confirmAction: "செயலை உறுதி செய்",
    confirmBtn: "ஆம், உறுதி",
    cancelBtn: "ரத்து செய்",
    conversationTitle: "உரையாடல்",
    manualsCount: "கையேடுகள்",
    snapBtn: "படம்",
    sendBtn: "அனுப்பு",
    inputPlaceholder: "கேள்வி எழுதுங்கள் அல்லது படம் எடுங்கள்...",
    approvalsTitle: "என் ஒப்புதல்கள் & முடிந்த வேலைகள்",
    manualsTitle: "பயன்படுத்திய கையேடுகள்",
    shiftHandover: "ஷிஃப்ட் ஒப்படைப்பு",
    createHandoverBtn: "ஷிஃப்ட் சுருக்கம் உருவாக்கு",
    startVoiceCta: "குரலில் வழிகாட்டி கேட்க தொடங்கு",
  },
  mr: {
    tabVoice: "आवाज",
    tabActions: "कामे",
    tabStatus: "माझी लाइन",
    tabTestDevice: "माइक तपासणी",
    startVoice: "हँड्स-फ्री आवाज सुरू करा",
    stopVoice: "आवाज बंद करा",
    stopTalking: "बोलणे थांबवा",
    tapToStart: "सुरू करण्यासाठी खाली दाबा",
    listeningHandsFree: "ऐकत आहे — बोला...",
    speakingInterrupt: "बोलत आहे — मध्ये थांबवू शकता",
    listeningToYou: "हो, बोला...",
    noiseFilter: "आवाज फिल्टर",
    confirmAction: "काम पक्के करा",
    confirmBtn: "हो, पक्के करा",
    cancelBtn: "रद्द करा",
    conversationTitle: "संभाषण",
    manualsCount: "मॅन्युअल",
    snapBtn: "फोटो",
    sendBtn: "पाठवा",
    inputPlaceholder: "प्रश्न लिहा किंवा फोटो घ्या...",
    approvalsTitle: "माझी मंजुरी व पूर्ण कामे",
    manualsTitle: "वापरलेले मॅन्युअल व तिकिटे",
    shiftHandover: "शिफ्ट हँडओव्हर",
    createHandoverBtn: "शिफ्ट हँडओव्हर रिपोर्ट तयार करा",
    startVoiceCta: "आवाजात उपाय ऐकण्यासाठी माइक सुरू करा",
  },
};

export function getWorkerStrings(lang: UiLang): WorkerStrings {
  return STRINGS[lang] ?? STRINGS.en;
}
