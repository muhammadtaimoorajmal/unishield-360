import { DEFAULT_LOCALE, LOCALE_CHOSEN_KEY, LOCALE_STORAGE_KEY } from "./config";

/**
 * Runs in <head> before the first paint (see the root layout). It sets `lang` and `dir`
 * on <html> from the saved choice, or from the browser's languages on a first visit, so
 * an Urdu page is laid out right to left from the start.
 *
 * Pages are pre-rendered in English. For another language the body stays hidden until
 * React has rendered the translated page (`data-locale-pending`, removed by the
 * I18nProvider), with a time-out so a failed script can never hide the page for good.
 *
 * A language taken from the browser's preferences (rather than the English default)
 * counts as the user's choice: it is kept, and saved to the account, at sign-in.
 */
export const LOCALE_INIT_SCRIPT = `(function(){try{var d=document.documentElement,l=localStorage.getItem("${LOCALE_STORAGE_KEY}");if(l!=="en"&&l!=="ur"){l=null;var n=navigator.languages||[navigator.language];for(var i=0;i<n.length&&!l;i++){var p=String(n[i]).toLowerCase().split("-")[0];if(p==="en"||p==="ur")l=p}if(l&&l!=="${DEFAULT_LOCALE}")sessionStorage.setItem("${LOCALE_CHOSEN_KEY}","1")}l=l||"${DEFAULT_LOCALE}";d.lang=l;d.dir=l==="ur"?"rtl":"ltr";if(l!=="${DEFAULT_LOCALE}"){d.setAttribute("data-locale-pending","");setTimeout(function(){d.removeAttribute("data-locale-pending")},2500)}}catch(_){}})()`;
