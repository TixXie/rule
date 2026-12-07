/// 在 QX 的归属地查询中显示国旗及英文国家、城市、运营商和 IP 详情。
(function () {
    if ($response.statusCode !== 200) {
        $done(null);
        return;
    }
    try {
        const data = JSON.parse($response.body);
        if (data.status === "fail" || !data.query) {
            $done(null);
            return;
        }
        const code = String(data.countryCode || "").toUpperCase();
        const flag = /^[A-Z]{2}$/.test(code) ? String.fromCodePoint(...[...code].map(c => 127397 + c.charCodeAt(0))) : "";
        const title = [flag, data.country || "Unknown country"].filter(Boolean).join(" ");
        const subtitle = (data.city || "Unknown city") + " (" + (data.org || data.isp || "Unknown provider") + ")";
        const description = "ISP: " + (data.isp || "Unknown") + "\nRegion: " + (data.regionName || "Unknown") + "\nIP: " + data.query + "\nTimezone: " + (data.timezone || "Unknown");
        $done({title, subtitle, ip: data.query, description});
    } catch (_) {
        $done(null);
    }
}());
