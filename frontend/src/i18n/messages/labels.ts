import { defineMessages } from "../define";

/** Names of policy events, review statuses and eligibility bands. */
export const labels = defineMessages({
  en: {
    eventType: {
      proximity: "Gender mixing",
      uniform: "Uniform policy",
    },
    eventTypeShort: {
      proximity: "Mixing",
      uniform: "Uniform",
    },
    eventStatus: {
      pending: "Awaiting review",
      confirmed: "Confirmed",
      dismissed: "Dismissed",
    },
    eligibility: {
      eligible: "Eligible",
      atRisk: "At risk",
      notEligible: "Not eligible",
    },
    component: {
      theory: "Theory",
      lab: "Lab",
    },
    courseComponent: "{course} ({component})",
    noInstructor: "Instructor not assigned",
  },
  ur: {
    eventType: {
      proximity: "صنفی اختلاط",
      uniform: "یونیفارم پالیسی",
    },
    eventTypeShort: {
      proximity: "اختلاط",
      uniform: "یونیفارم",
    },
    eventStatus: {
      pending: "جائزے کا منتظر",
      confirmed: "تصدیق شدہ",
      dismissed: "مسترد",
    },
    eligibility: {
      eligible: "اہل",
      atRisk: "خطرے میں",
      notEligible: "نااہل",
    },
    component: {
      theory: "تھیوری",
      lab: "لیب",
    },
    courseComponent: "{course} ({component})",
    noInstructor: "استاد مقرر نہیں",
  },
});
