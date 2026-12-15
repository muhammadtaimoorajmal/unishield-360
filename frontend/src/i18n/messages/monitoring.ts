import { defineMessages } from "../define";

/** Live monitoring: the camera feed, pipeline status and policy legend. */
export const monitoring = defineMessages({
  en: {
    header: {
      title: "Live monitoring",
      description:
        "Detections are drawn on the feed in real time. Possible violations are saved with evidence and sent to the review queue.",
      openReviewQueue: "Open review queue",
    },
    feed: {
      cameraName: "Camera {number}",
      live: "Live",
      offline: "Offline",
      connecting: "Connecting",
      reconnect: "Reconnect",
      fullScreen: "Full screen",
      alt: "Live camera feed with detections",
      unavailable: "Camera feed unavailable",
      disabled: "The camera pipeline is switched off on the server ({setting}).",
      notStreaming: "The server is not streaming right now.",
      connectingToCamera: "Connecting to camera…",
    },
    pipeline: {
      title: "Pipeline",
      description: "Live status from the server",
      camera: "Camera",
      throughput: "Throughput",
      model: "Detection model",
    },
    policies: {
      title: "Active policies",
      mixingTitle: "Gender mixing",
      mixingText: "A man and a woman detected close together.",
      uniformTitle: "Uniform (men only)",
      uniformText: "White shirt with grey or black trousers.",
    },
    legend: {
      title: "Overlay legend",
      compliant: "Compliant / no issue",
      violation: "Possible violation",
      notApplied: "Detected, policy not applied",
    },
  },
  ur: {
    header: {
      title: "براہِ راست نگرانی",
      description:
        "شناخت کی گئی چیزیں فیڈ پر فوراً نشان زد ہوتی ہیں۔ ممکنہ خلاف ورزیاں ثبوت کے ساتھ محفوظ ہو کر جائزے کی قطار میں بھیج دی جاتی ہیں۔",
      openReviewQueue: "جائزے کی قطار کھولیں",
    },
    feed: {
      cameraName: "کیمرا {number}",
      live: "براہِ راست",
      offline: "آف لائن",
      connecting: "رابطہ ہو رہا ہے",
      reconnect: "دوبارہ رابطہ کریں",
      fullScreen: "پوری اسکرین",
      alt: "شناخت کے نشانات کے ساتھ کیمرے کی براہِ راست فیڈ",
      unavailable: "کیمرے کی فیڈ دستیاب نہیں",
      disabled: "سرور پر کیمرا پائپ لائن بند ہے ({setting})۔",
      notStreaming: "سرور اس وقت فیڈ نشر نہیں کر رہا۔",
      connectingToCamera: "کیمرے سے رابطہ ہو رہا ہے…",
    },
    pipeline: {
      title: "پائپ لائن",
      description: "سرور سے براہِ راست کیفیت",
      camera: "کیمرا",
      throughput: "رفتار",
      model: "شناخت کا ماڈل",
    },
    policies: {
      title: "نافذ پالیسیاں",
      mixingTitle: "صنفی اختلاط",
      mixingText: "ایک مرد اور ایک خاتون ایک دوسرے کے قریب پائے گئے۔",
      uniformTitle: "یونیفارم (صرف مرد)",
      uniformText: "سفید قمیص کے ساتھ سلیٹی یا سیاہ پتلون۔",
    },
    legend: {
      title: "نشانات کی وضاحت",
      compliant: "پالیسی کے مطابق / کوئی مسئلہ نہیں",
      violation: "ممکنہ خلاف ورزی",
      notApplied: "شناخت ہوئی، پالیسی لاگو نہیں",
    },
  },
});
