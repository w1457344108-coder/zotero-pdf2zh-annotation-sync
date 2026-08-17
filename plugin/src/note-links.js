var PDF2ZHSync = globalThis.PDF2ZHSync || (globalThis.PDF2ZHSync = {});

function addEnglishLink(noteHTML, sourceURI, targetURI) {
  if (typeof noteHTML !== "string" || !sourceURI || !targetURI || noteHTML.includes(targetURI)) return noteHTML;
  const annotationKey = String(sourceURI).match(/[?&]annotation=([^&#"']+)/i)?.[1];
  const hrefPattern = annotationKey
    ? `[^"']*[?&]annotation=${escapeRegExp(annotationKey)}(?:[&#][^"']*)?`
    : escapeRegExp(sourceURI);
  const anchor = new RegExp(`(<a\\s+[^>]*href=["']${hrefPattern}["'][^>]*>.*?<\\/a>)`, "i");
  if (!anchor.test(noteHTML)) return noteHTML;
  const english = `<span> | </span><a href="${escapeHTMLAttribute(targetURI)}">\u82f1\u6587\u539f\u6587</a>`;
  return noteHTML.replace(anchor, `$1<span>\u8bd1\u6587\u6807\u6ce8</span>${english}`);
}

function escapeRegExp(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function escapeHTMLAttribute(value) {
  return String(value).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
}

PDF2ZHSync.addEnglishLink = addEnglishLink;
