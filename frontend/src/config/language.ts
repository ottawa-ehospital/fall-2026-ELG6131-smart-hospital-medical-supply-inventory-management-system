import { apiFetch } from "./auth";

// English / French support: interface text, speech settings and the extra
// prompt rule that tells the assistant which language to answer in.

export type Language = "en" | "fr";

export const LANGUAGE_STORAGE_KEY = "ehospital-language";

// Speech recognition and browser voice settings.
export const SPEECH_LANG: Record<Language, string> = {
  en: "en-US",
  fr: "fr-CA",
};

export const UI_TEXT = {
  en: {
    title: "eHospital Mental Health Assistant",
    subtitle: "Evidence-based depression information",
    greeting:
      "Hi, I'm the eHospital mental health assistant. Ask me about depression, or look up a patient record. How can I help?",
    placeholder: "Type a message...",
    send: "Send",
    loading: "Loading...",
    error: "Sorry, something went wrong. Please try again.",
    sources: "Sources",
    voiceExample: 'Ask a question by voice, for example: "What can help with mild depression?"',
    statusIdle: "Tap the button and ask a question",
    statusListening: "Listening… speak now",
    statusThinking: "Searching the evidence…",
    statusSpeaking: "Speaking…",
    statusUnsupported: "Voice input is not supported in this browser. Please use Google Chrome.",
    tapToSpeak: "Tap to speak",
    stopListening: "Stop listening",
    stopSpeaking: "Stop speaking",
    thinking: "Thinking…",
    keepListening: "Keep listening after each answer",
    naturalVoice: "Natural voice (OpenAI)",
    backToChat: "Back to Chat",
    noAnswer: "Sorry, I could not find an answer.",
    backendDown: "Could not reach the chatbot. Is the backend running?",
    micBlocked: "Microphone access is blocked. Allow it in the browser and try again.",
    speechError: "Speech recognition error",
    you: "You",
    helpful: "Helpful",
    notHelpful: "Not helpful",
    thanks: "Thanks for your feedback",
    feedbackSummary: "Feedback summary",
    auditLog: "Audit log",
    signIn: "Sign in",
    signOut: "Sign out",
    signedInAs: "Signed in as",
    username: "Username",
    password: "Password",
    wrongPassword: "Wrong username or password.",
    signInNote: "Prototype sign-in for the course demo. Accounts are set by the project team.",
    checking: "Loading…",
    patientSummary: "Patient summary",
    summaryPlaceholder: "Patient name or ID",
    generate: "Generate",
    summaryRequest: "Patient summary with evidence:",
    recordHeading: "Patient record",
    fromDatabase: "from the eHospital database",
    evidenceHeading: "Relevant evidence",
    fromKnowledgeBase: "from the knowledge base",
    name: "Name",
    dob: "Date of birth",
    gender: "Gender",
    medicalHistory: "Medical history",
    diagnoses: "Diagnoses",
    familyHistory: "Family history",
    noneRecorded: "none recorded",
    since: "since",
    followUp: "follow-up required",
    notFoundPatient: "No matching patient was found.",
    multipleMatches: "Several patients match. Please enter the patient ID:",
  },
  fr: {
    title: "Assistant en santé mentale eHospital",
    subtitle: "Information fondée sur les données probantes sur la dépression",
    greeting:
      "Bonjour, je suis l'assistant en santé mentale d'eHospital. Posez-moi une question sur la dépression ou consultez le dossier d'un patient. Comment puis-je vous aider?",
    placeholder: "Écrivez un message...",
    send: "Envoyer",
    loading: "Chargement...",
    error: "Désolé, une erreur s'est produite. Veuillez réessayer.",
    sources: "Sources",
    voiceExample:
      "Posez une question à voix haute, par exemple : « Qu'est-ce qui peut aider en cas de dépression légère? »",
    statusIdle: "Appuyez sur le bouton et posez une question",
    statusListening: "À l'écoute… parlez maintenant",
    statusThinking: "Recherche des données probantes…",
    statusSpeaking: "Lecture de la réponse…",
    statusUnsupported:
      "La saisie vocale n'est pas prise en charge par ce navigateur. Veuillez utiliser Google Chrome.",
    tapToSpeak: "Appuyez pour parler",
    stopListening: "Arrêter l'écoute",
    stopSpeaking: "Arrêter la lecture",
    thinking: "Réflexion…",
    keepListening: "Continuer l'écoute après chaque réponse",
    naturalVoice: "Voix naturelle (OpenAI)",
    backToChat: "Retour au clavardage",
    noAnswer: "Désolé, je n'ai pas trouvé de réponse.",
    backendDown: "Impossible de joindre le chatbot. Le serveur est-il en marche?",
    micBlocked: "L'accès au microphone est bloqué. Autorisez-le dans le navigateur et réessayez.",
    speechError: "Erreur de reconnaissance vocale",
    you: "Vous",
    helpful: "Utile",
    notHelpful: "Pas utile",
    thanks: "Merci pour votre rétroaction",
    feedbackSummary: "Résumé des rétroactions",
    auditLog: "Journal d'audit",
    signIn: "Se connecter",
    signOut: "Se déconnecter",
    signedInAs: "Connecté en tant que",
    username: "Nom d'utilisateur",
    password: "Mot de passe",
    wrongPassword: "Nom d'utilisateur ou mot de passe incorrect.",
    signInNote: "Connexion prototype pour la démonstration du cours. Les comptes sont créés par l'équipe.",
    checking: "Chargement…",
    patientSummary: "Résumé patient",
    summaryPlaceholder: "Nom ou numéro du patient",
    generate: "Générer",
    summaryRequest: "Résumé du patient avec données probantes :",
    recordHeading: "Dossier du patient",
    fromDatabase: "de la base de données eHospital",
    evidenceHeading: "Données probantes pertinentes",
    fromKnowledgeBase: "de la base de connaissances",
    name: "Nom",
    dob: "Date de naissance",
    gender: "Sexe",
    medicalHistory: "Antécédents médicaux",
    diagnoses: "Diagnostics",
    familyHistory: "Antécédents familiaux",
    noneRecorded: "aucun enregistré",
    since: "depuis",
    followUp: "suivi requis",
    notFoundPatient: "Aucun patient correspondant n'a été trouvé.",
    multipleMatches: "Plusieurs patients correspondent. Veuillez entrer le numéro du patient :",
  },
} as const;

// Backend base URL, e.g. http://localhost:8080 (from the /chatbot address).
export function backendUrl(chatbotApiUrl: string): string {
  return chatbotApiUrl.replace(/\/chatbot\/?$/, "");
}

export type Rating = "up" | "down";

// Send a thumbs up / down to the backend. Failures are only logged.
export async function sendFeedback(
  chatbotApiUrl: string,
  feedback: {
    feedback_id: string;
    rating: Rating;
    mode: "text" | "voice";
    language: Language;
    question?: string;
    answer?: string;
    sources?: string[];
    response_id?: string | null;
  }
) {
  try {
    await apiFetch(`${backendUrl(chatbotApiUrl)}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(feedback),
    });
  } catch (error) {
    console.warn("Could not send feedback:", error);
  }
}

// Added to the assistant instructions for each request.
export function languageInstruction(language: Language): string {
  if (language === "fr") {
    return `
- The user has chosen French. Always reply in Canadian French, even if the question is written in English. The users are clinicians: always use the formal "vous", never "tu".
- The knowledge base documents are in English: search them with English keywords, then answer in French. Keep evidence IDs and paper titles in their original English.
- If you cannot find relevant evidence, say: « Je n'ai pas trouvé de données probantes fiables à ce sujet dans notre base de connaissances. »`;
  }
  return `
- Reply in English.`;
}

export function readSavedLanguage(): Language {
  try {
    return localStorage.getItem(LANGUAGE_STORAGE_KEY) === "fr" ? "fr" : "en";
  } catch {
    return "en";
  }
}

export function saveLanguage(language: Language) {
  try {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, language);
  } catch {
    // Storage unavailable; the choice just won't be remembered.
  }
}
