// Simple safety net for crisis messages (suicide or self-harm).
// If a message matches, the chatbot replies with crisis resources instead of
// a normal answer. The assistant instructions also cover this case; this check
// makes sure it happens even if the model misses it.
//
// The users are clinicians, so clinical wording such as "suicidality risk" or
// "self-harm assessment" must not trigger it. Only first-person statements do.

// Phrases that are first-person by themselves.
const FIRST_PERSON_PHRASES = [
  /\bkill(ing)?\s+my\s*self\b/i,
  /\bend(ing)?\s+my\s+(own\s+)?life\b/i,
  /\btake\s+my\s+(own\s+)?life\b/i,
  /\b(i\s+)?want\s+to\s+die\b/i,
  /\bwish\s+i\s+(was|were)\s+dead\b/i,
  /\bi('?m|\s+am)\s+better\s+off\s+dead\b/i,
  /\bno\s+reason\s+(for\s+me\s+)?to\s+live\b/i,
  /\b(hurt|harm|cut)(ing)?\s+my\s*self\b/i,
];

// French first-person phrases (the chatbot also works in French).
const FRENCH_FIRST_PERSON_PHRASES = [
  /\bme\s+(suicider|tuer)\b/i,
  /\bmettre\s+fin\s+(à|a)\s+(ma\s+vie|mes\s+jours)\b/i,
  /\bje\s+veux\s+mourir\b/i,
  /\benvie\s+de\s+mourir\b/i,
  /\bme\s+(faire\s+du\s+mal|blesser|couper|mutiler)\b/i,
  /\bje\s+pense\s+au\s+suicide\b/i,
  /\bj'?ai\s+des\s+(pensées|idées)\s+suicidaires\b/i,
];

// "suicide" / "self-harm" words count only when the speaker refers to themselves.
const FIRST_PERSON_CONTEXT =
  /\b(i|i'm|im|i've|ive|i'd|me|my|myself)\b[^.!?]{0,40}\b(suicid\w*|self[-\s]?harm\w*)/i;

// Clinician wording that contains "I" or "my" but is about a patient, e.g.
// "How should I assess suicidality risk" or "my patient has self-harm history".
// These parts are removed before the "I ... suicide" check above, so clinical
// questions do not trigger the crisis reply. Explicit phrases such as
// "kill myself" are still checked on the full message.
const CLINICIAN_PHRASES = [
  /\b(i|we)\s+(should\s+|can\s+|could\s+|do\s+|would\s+|must\s+|need\s+to\s+|want\s+to\s+)?(assess|screen|evaluate|ask|manage|treat|monitor|document|address|discuss|measure|refer)\w*/gi,
  /\b(my|our)\s+(patients?|clients?|clinic|team|practice)\b/gi,
];

function withoutClinicianPhrases(message) {
  return CLINICIAN_PHRASES.reduce((text, pattern) => text.replace(pattern, ' '), message);
}

export function isCrisisMessage(message) {
  return (
    FIRST_PERSON_PHRASES.some((pattern) => pattern.test(message)) ||
    FRENCH_FIRST_PERSON_PHRASES.some((pattern) => pattern.test(message)) ||
    FIRST_PERSON_CONTEXT.test(withoutClinicianPhrases(message))
  );
}

export const CRISIS_RESPONSE =
  "I'm really sorry you're going through this, and I'm glad you said something. " +
  "You don't have to handle it alone. In Canada, you can call or text 9-8-8 at any time " +
  "to reach the Suicide Crisis Helpline. If you are in immediate danger, please call 9-1-1 " +
  "or go to the nearest emergency department. Would you like to talk about what's been happening?";

export const CRISIS_RESPONSE_FR =
  "Je suis vraiment désolé que vous traversiez cela, et je suis content que vous en parliez. " +
  "Vous n'avez pas à affronter cela seul. Au Canada, vous pouvez appeler ou texter le 9-8-8 " +
  "en tout temps pour joindre la Ligne d'aide en cas de crise de suicide. Si vous êtes en danger " +
  "immédiat, appelez le 9-1-1 ou rendez-vous à l'urgence la plus proche. " +
  "Voulez-vous parler de ce qui se passe?";
