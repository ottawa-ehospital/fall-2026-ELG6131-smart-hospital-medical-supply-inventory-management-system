export type AppConfig = {
  chatbotApiUrl: string;
  realtimeRelayUrl: string;
  fileSearchApiUrl: string;
};

const DEFAULT_CHATBOT_API_URL = "http://localhost:8080/chatbot";
const DEFAULT_REALTIME_RELAY_URL = "ws://localhost:8080";

const getEnv = (key: string): string | undefined => {
  const value = process.env[key];
  return value && value.trim().length > 0 ? value : undefined;
};

const chatbotApiUrl = getEnv("NEXT_PUBLIC_CHATBOT_API_URL") ?? DEFAULT_CHATBOT_API_URL;
const realtimeRelayUrl = getEnv("NEXT_PUBLIC_REALTIME_RELAY_URL") ?? DEFAULT_REALTIME_RELAY_URL;
const fileSearchApiUrl = getEnv("NEXT_PUBLIC_FILE_SEARCH_API_URL") ?? chatbotApiUrl;

export const appConfig: AppConfig = {
  chatbotApiUrl,
  realtimeRelayUrl,
  fileSearchApiUrl,
};
