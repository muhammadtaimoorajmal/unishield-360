import { defineMessages } from "../define";

/** The student directory and each student's attendance by course. */
export const students = defineMessages({
  en: {
    title: "Students",
    description: "Every student on record. Open a student to see their attendance in each course.",
    search: {
      label: "Search students",
      placeholder: "Search by name, roll number or department",
    },
    filter: {
      gender: "Gender",
    },
    table: {
      student: "Student",
      rollNo: "Roll number",
      gender: "Gender",
      department: "Department",
      semester: "Semester",
      portalAccess: "Portal access",
    },
    access: {
      canSignIn: "Can sign in",
      noAccount: "No account",
    },
    empty: {
      noneTitle: "No students yet",
      noneDescription: "Students are added when they are enrolled in a course.",
      noMatchTitle: "No matching students",
      noMatchDescription: "Try another search or filter.",
    },
    showing: {
      one: "Showing {shown} of {count} student",
      other: "Showing {shown} of {count} students",
    },
    attendance: {
      notEnrolled: "Not enrolled in any course",
      counts: "{attended} attended · {absent} absent · {held} held · {upcoming} upcoming",
    },
  },
  ur: {
    title: "طلبہ",
    description: "ریکارڈ میں موجود تمام طلبہ۔ کسی طالب علم کو کھول کر ہر کورس میں اس کی حاضری دیکھیں۔",
    search: {
      label: "طلبہ تلاش کریں",
      placeholder: "نام، رول نمبر یا شعبے سے تلاش کریں",
    },
    filter: {
      gender: "جنس",
    },
    table: {
      student: "طالب علم",
      rollNo: "رول نمبر",
      gender: "جنس",
      department: "شعبہ",
      semester: "سمسٹر",
      portalAccess: "پورٹل تک رسائی",
    },
    access: {
      canSignIn: "سائن اِن کر سکتا ہے",
      noAccount: "کوئی اکاؤنٹ نہیں",
    },
    empty: {
      noneTitle: "ابھی کوئی طالب علم نہیں",
      noneDescription: "طلبہ کسی کورس میں داخلے کے وقت شامل ہوتے ہیں۔",
      noMatchTitle: "کوئی مماثل طالب علم نہیں ملا",
      noMatchDescription: "کوئی اور تلاش یا فلٹر آزمائیں۔",
    },
    showing: {
      one: "{count} میں سے {shown} طالب علم دکھایا جا رہا ہے",
      other: "{count} میں سے {shown} طلبہ دکھائے جا رہے ہیں",
    },
    attendance: {
      notEnrolled: "کسی کورس میں داخلہ نہیں",
      counts: "{attended} حاضر · {absent} غیر حاضر · {held} منعقدہ · {upcoming} آئندہ",
    },
  },
});
