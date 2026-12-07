/// 仅格式化所查询节点的接口响应，不另行请求网络或读取设备定位。
(function () {
    var response = typeof $response === "object" && $response ? $response : {};
    function failed(reason) {
        $done({title: "IP lookup failed", subtitle: reason, ip: "", description: "The selected node's location could not be queried.\n" + reason});
    }
    try {
        var data = typeof response.body === "object" ? response.body : JSON.parse(response.body);
        if (!data || data.status === "fail" || !data.query) {
            failed(data && data.message ? String(data.message) : "No IP returned by the location service");
            return;
        }
        var code = String(data.countryCode || "").toUpperCase();
        var flag = "";
        if (/^[A-Z]{2}$/.test(code)) {
            for (var i = 0; i < 2; i++) {
                flag += String.fromCharCode(0xD83C, 0xDDE6 + code.charCodeAt(i) - 65);
            }
        }
        var title = (flag ? flag + " " : "") + (data.country || "Unknown country");
        var subtitle = (data.city || "Unknown city") + " (" + (data.org || data.isp || "Unknown provider") + ")";
        var description = "ISP: " + (data.isp || "Unknown") + "\nRegion: " + (data.regionName || "Unknown") + "\nIP: " + data.query + "\nTimezone: " + (data.timezone || "Unknown");
        $done({title: title, subtitle: subtitle, ip: data.query, description: description});
    } catch (error) {
        failed("Invalid location response" + (response.statusCode ? " (HTTP " + response.statusCode + ")" : ""));
    }
}());
