export const THEME_KEY = "theme";

// Runs before the first paint: the saved choice, otherwise the system setting.
export const THEME_SCRIPT = `(function(){var t;try{t=localStorage.getItem("${THEME_KEY}")}catch(e){}
var d=t?t==="dark":matchMedia("(prefers-color-scheme: dark)").matches;
document.documentElement.classList.toggle("dark",d)})()`;
