import { defineMessages } from "../define";

/** The review queue: policy events awaiting a human decision. */
export const review = defineMessages({
  en: {
    header: {
      title: "Review queue",
      description:
        "Every detection is a flag for a person to check, never an automatic penalty. Confirm what the evidence shows, or dismiss it.",
    },
    filters: {
      status: "Status",
      policy: "Policy",
      allTypes: "All types",
    },
    empty: {
      pendingTitle: "Nothing awaiting review",
      pendingText: "New detections appear here automatically as cameras report them.",
      otherTitle: "No events here",
      otherText: "Try another status or policy filter.",
    },
    showingNewest: {
      one: "Showing the newest event. Review it to see older ones.",
      other: "Showing the newest {count} events. Review these to see older ones.",
    },
    actions: {
      dismiss: "Dismiss",
      reopen: "Reopen",
    },
    toast: {
      confirmed: "Event confirmed",
      dismissed: "Event dismissed",
      reopened: "Event reopened",
      summary: "{type} · {camera}",
      failed: "Could not update the event",
    },
    detail: {
      subtitle: "{camera} · {time}",
      status: "Status",
      confidence: "Confidence",
      camera: "Camera",
      detected: "Detected",
      reviewed: "Reviewed",
      details: "Details",
      noDetails: "No details recorded",
      people: "People involved",
      noCrop: "No close-up",
      view: "Evidence",
      snapshot: "Snapshot",
      clip: "Clip",
      timesSeen: "Times seen",
      lastSeen: "Last seen",
      evidenceDeleted: "Its snapshot, close-ups and clip were deleted on {date} under the evidence retention policy. The event and its review stay on record.",
    },
    event: {
      mixing: "A man ({man}) and a woman ({woman}) within {distance} m of each other for {seconds} s",
      mixingTogether: "A man ({man}) and a woman ({woman}) walking together, {distance} m apart, for {seconds} s",
      uniform: "A man ({track}) not in uniform",
      man: "Man {track}",
      woman: "Woman {track}",
      cropAlt: "Close-up of {person}",
    },
    evidenceAlt: {
      proximity: "Evidence for gender mixing event {id}",
      uniform: "Evidence for uniform policy event {id}",
    },
    card: {
      openEvidence: "Open evidence for event {id}",
      detectorConfidence: "Detector confidence",
      seen: "Seen {count}×",
      seenTitle: "The same people raised this event {count} times; last seen {time}",
      hasClip: "A clip of the event is available",
    },
  },
  ur: {
    header: {
      title: "جائزے کی قطار",
      description:
        "ہر شناخت صرف ایک نشاندہی ہے جس کی جانچ کسی فرد کو کرنی ہے، یہ کبھی خودکار سزا نہیں۔ ثبوت جو دکھائے اس کی تصدیق کریں، یا اسے مسترد کریں۔",
    },
    filters: {
      status: "کیفیت",
      policy: "پالیسی",
      allTypes: "تمام اقسام",
    },
    empty: {
      pendingTitle: "جائزے کا کوئی واقعہ منتظر نہیں",
      pendingText: "کیمروں کی اطلاع پر نئی شناختیں یہاں خود بخود ظاہر ہو جاتی ہیں۔",
      otherTitle: "یہاں کوئی واقعہ نہیں",
      otherText: "کوئی دوسری کیفیت یا پالیسی فلٹر آزمائیں۔",
    },
    showingNewest: {
      one: "تازہ ترین واقعہ دکھایا جا رہا ہے۔ پرانے واقعات دیکھنے کے لیے اس کا جائزہ لیں۔",
      other: "تازہ ترین {count} واقعات دکھائے جا رہے ہیں۔ پرانے واقعات دیکھنے کے لیے ان کا جائزہ لیں۔",
    },
    actions: {
      dismiss: "مسترد کریں",
      reopen: "دوبارہ کھولیں",
    },
    toast: {
      confirmed: "واقعے کی تصدیق ہو گئی",
      dismissed: "واقعہ مسترد کر دیا گیا",
      reopened: "واقعہ دوبارہ کھول دیا گیا",
      summary: "{type} · {camera}",
      failed: "واقعہ اپ ڈیٹ نہیں ہو سکا",
    },
    detail: {
      subtitle: "{camera} · {time}",
      status: "کیفیت",
      confidence: "اعتماد کی سطح",
      camera: "کیمرا",
      detected: "شناخت کا وقت",
      reviewed: "جائزے کا وقت",
      details: "تفصیلات",
      noDetails: "کوئی تفصیل درج نہیں",
      people: "شامل افراد",
      noCrop: "قریبی تصویر نہیں",
      view: "ثبوت",
      snapshot: "تصویر",
      clip: "ویڈیو",
      timesSeen: "کتنی بار دیکھا گیا",
      lastSeen: "آخری بار دیکھا گیا",
      evidenceDeleted: "ثبوت محفوظ رکھنے کی پالیسی کے تحت اس کی تصویر، قریبی تصاویر اور ویڈیو {date} کو حذف کر دی گئیں۔ واقعہ اور اس کا جائزہ ریکارڈ میں موجود ہیں۔",
    },
    event: {
      mixing: "ایک مرد ({man}) اور ایک خاتون ({woman}) {seconds} سیکنڈ تک ایک دوسرے سے {distance} میٹر کے اندر",
      mixingTogether: "ایک مرد ({man}) اور ایک خاتون ({woman}) {seconds} سیکنڈ تک {distance} میٹر کے فاصلے پر ساتھ چلتے ہوئے",
      uniform: "ایک مرد ({track}) یونیفارم میں نہیں",
      man: "مرد {track}",
      woman: "خاتون {track}",
      cropAlt: "{person} کی قریبی تصویر",
    },
    evidenceAlt: {
      proximity: "صنفی اختلاط کے واقعہ {id} کا ثبوت",
      uniform: "یونیفارم پالیسی کے واقعہ {id} کا ثبوت",
    },
    card: {
      openEvidence: "واقعہ {id} کا ثبوت کھولیں",
      detectorConfidence: "شناخت کار کی اعتماد کی سطح",
      seen: "{count} بار دیکھا گیا",
      seenTitle: "انہی افراد کی وجہ سے یہ واقعہ {count} بار پیش آیا؛ آخری بار {time}",
      hasClip: "واقعے کی ویڈیو دستیاب ہے",
    },
  },
});
