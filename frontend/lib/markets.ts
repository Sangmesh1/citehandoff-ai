export const markets = {
  IN: ["India", "INR"], US: ["United States", "USD"],
  GB: ["United Kingdom", "GBP"], EU: ["Europe", "EUR"],
} as const;

export const planNames = { free: "Free Pilot", starter: "Starter Growth", pro: "Pro Scale" };
export type Region = keyof typeof markets;
export type Tier = keyof typeof planNames;
