const original = $request.url;
const modified = original.replace(new RegExp("(^https?:\\/\\/[\\w-]+\\.googlevideo\\.com\\/(?!dclk_video_ads).+?)&ctier=L(&.+?),ctier,(.+)"), "$1$2$3");
const host = value => (value.match(/^https?:\/\/([^/]+)/i) || [])[1];
if (modified !== original && host(modified) === host(original)) {
    const path = modified.replace(/^https?:\/\/[^/]+/i, '') || '/';
    $done({path});
} else {
    $done({});
}
