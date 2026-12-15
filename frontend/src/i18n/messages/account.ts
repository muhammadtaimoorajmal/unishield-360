import { defineMessages } from "../define";

/** My account: profile, language, appearance, password, signed-in devices and activity. */
export const account = defineMessages({
  en: {
    page: {
      title: "My account",
      description: "Your profile, security, signed-in devices and display preferences.",
    },
    profile: {
      title: "Profile",
      hint: {
        student: "Your record is managed by the institution. Ask the administration office to correct it.",
        owner:
          "You can change your display name. Your role and email can be changed by another platform owner or from the server command line.",
        admin: "You can change your display name. Your role and email are managed by the platform owner.",
        staff: "You can change your display name. Your role and email are managed by an administrator.",
      },
      email: "Email",
      rollNumber: "Roll number",
      department: "Department",
      lastSignIn: "Last sign-in",
      firstSession: "This is your first session",
    },
    name: {
      label: "Display name",
      save: "Save name",
      edit: "Edit display name",
      updated: "Name updated",
      updateFailed: "Could not update your name",
    },
    language: {
      title: "Language",
      description:
        "Choose the language for UniShield 360. It is saved to your account and used on every device you sign in on.",
    },
    appearance: {
      title: "Appearance",
      description: "Saved in this browser.",
    },
    password: {
      title: "Change password",
      description: "You will be signed out of every device and asked to sign in again.",
      current: "Current password",
      new: "New password",
      newHint: "At least 10 characters. A short phrase is easy to remember and hard to guess.",
      repeat: "Repeat new password",
      mismatch: "The passwords do not match.",
      submit: "Change password",
      changed: "Password changed",
      changedDescription: "Sign in again with your new password.",
    },
    devices: {
      title: "Signed-in devices",
      description: "Browsers where your account is signed in. Sign out any you do not recognise.",
      thisDevice: "This device",
      unknownAddress: "Unknown address",
      meta: "{address} · signed in {signedIn} · active {active}",
      signOut: "Sign out",
      signOutDevice: "Sign out {device}",
      signOutOthers: "Sign out others",
      confirmOne: {
        title: "Sign out this device?",
        description: "{device} will need to sign in again.",
        confirm: "Sign out device",
      },
      confirmOthers: {
        title: "Sign out all other devices?",
        description: "Every browser except this one will need to sign in again.",
        confirm: "Sign out others",
      },
      signedOut: "Device signed out",
      signOutFailed: "Could not sign out the device",
      othersSignedOut: { one: "{count} device signed out", other: "{count} devices signed out" },
      othersFailed: "Could not sign out other devices",
    },
    activity: {
      title: "Recent activity",
      description: "Sign-ins and changes to your account, including those made by an administrator.",
      emptyTitle: "No activity yet",
      emptyText: "Your sign-ins and account changes appear here.",
      by: "By {name}",
      theSystem: "the system",
    },
  },
  ur: {
    page: {
      title: "میرا اکاؤنٹ",
      description: "آپ کی پروفائل، سکیورٹی، سائن اِن شدہ ڈیوائسز اور ڈسپلے کی ترجیحات۔",
    },
    profile: {
      title: "پروفائل",
      hint: {
        student: "آپ کا ریکارڈ ادارہ سنبھالتا ہے۔ کسی درستی کے لیے انتظامیہ کے دفتر سے رابطہ کریں۔",
        owner:
          "آپ اپنا ظاہری نام تبدیل کر سکتے ہیں۔ آپ کا کردار اور ای میل کوئی دوسرا پلیٹ فارم کا مالک تبدیل کر سکتا ہے، یا انہیں سرور کی کمانڈ لائن سے تبدیل کیا جا سکتا ہے۔",
        admin: "آپ اپنا ظاہری نام تبدیل کر سکتے ہیں۔ آپ کا کردار اور ای میل پلیٹ فارم کا مالک سنبھالتا ہے۔",
        staff: "آپ اپنا ظاہری نام تبدیل کر سکتے ہیں۔ آپ کا کردار اور ای میل منتظم سنبھالتا ہے۔",
      },
      email: "ای میل",
      rollNumber: "رول نمبر",
      department: "شعبہ",
      lastSignIn: "آخری سائن اِن",
      firstSession: "یہ آپ کا پہلا سیشن ہے",
    },
    name: {
      label: "ظاہری نام",
      save: "نام محفوظ کریں",
      edit: "ظاہری نام میں ترمیم کریں",
      updated: "نام تبدیل ہو گیا",
      updateFailed: "آپ کا نام تبدیل نہیں ہو سکا",
    },
    language: {
      title: "زبان",
      description:
        "UniShield 360 کی زبان منتخب کریں۔ یہ آپ کے اکاؤنٹ میں محفوظ ہو جاتی ہے اور ہر اس ڈیوائس پر استعمال ہوتی ہے جس پر آپ سائن اِن کریں۔",
    },
    appearance: {
      title: "ظاہری انداز",
      description: "اس براؤزر میں محفوظ ہے۔",
    },
    password: {
      title: "پاس ورڈ تبدیل کریں",
      description: "آپ ہر ڈیوائس سے سائن آؤٹ ہو جائیں گے اور آپ کو دوبارہ سائن اِن کرنا ہو گا۔",
      current: "موجودہ پاس ورڈ",
      new: "نیا پاس ورڈ",
      newHint: "کم از کم 10 حروف۔ ایک مختصر جملہ یاد رکھنا آسان اور اندازہ لگانا مشکل ہوتا ہے۔",
      repeat: "نیا پاس ورڈ دوبارہ درج کریں",
      mismatch: "دونوں پاس ورڈ ایک جیسے نہیں ہیں۔",
      submit: "پاس ورڈ تبدیل کریں",
      changed: "پاس ورڈ تبدیل ہو گیا",
      changedDescription: "اپنے نئے پاس ورڈ کے ساتھ دوبارہ سائن اِن کریں۔",
    },
    devices: {
      title: "سائن اِن شدہ ڈیوائسز",
      description: "وہ براؤزر جن میں آپ کا اکاؤنٹ سائن اِن ہے۔ جسے آپ نہ پہچانیں اسے سائن آؤٹ کر دیں۔",
      thisDevice: "یہ ڈیوائس",
      unknownAddress: "نامعلوم پتہ",
      meta: "{address} · سائن اِن {signedIn} · فعال {active}",
      signOut: "سائن آؤٹ کریں",
      signOutDevice: "{device} کو سائن آؤٹ کریں",
      signOutOthers: "باقی سب سائن آؤٹ کریں",
      confirmOne: {
        title: "اس ڈیوائس کو سائن آؤٹ کریں؟",
        description: "{device} پر دوبارہ سائن اِن کرنا ہو گا۔",
        confirm: "ڈیوائس سائن آؤٹ کریں",
      },
      confirmOthers: {
        title: "باقی تمام ڈیوائسز سائن آؤٹ کریں؟",
        description: "اس براؤزر کے سوا ہر براؤزر پر دوبارہ سائن اِن کرنا ہو گا۔",
        confirm: "باقی سب سائن آؤٹ کریں",
      },
      signedOut: "ڈیوائس سائن آؤٹ ہو گئی",
      signOutFailed: "ڈیوائس سائن آؤٹ نہیں ہو سکی",
      othersSignedOut: { one: "{count} ڈیوائس سائن آؤٹ ہو گئی", other: "{count} ڈیوائسز سائن آؤٹ ہو گئیں" },
      othersFailed: "باقی ڈیوائسز سائن آؤٹ نہیں ہو سکیں",
    },
    activity: {
      title: "حالیہ سرگرمی",
      description: "سائن اِن اور آپ کے اکاؤنٹ میں تبدیلیاں، بشمول وہ جو کسی منتظم نے کیں۔",
      emptyTitle: "ابھی کوئی سرگرمی نہیں",
      emptyText: "آپ کے سائن اِن اور اکاؤنٹ کی تبدیلیاں یہاں نظر آئیں گی۔",
      by: "{name} کی جانب سے",
      theSystem: "نظام",
    },
  },
});
