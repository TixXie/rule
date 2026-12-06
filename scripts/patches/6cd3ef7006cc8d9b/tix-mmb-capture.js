(() => {
    const endpoint = /^https:\/\/apapia-sqk-weblogic\.manmanbuy\.com\/baoliao\/center\/menu(?:\?|$)/;
    if (!endpoint.test($request.url || "")) {
        $done({});
        return;
    }
    const excluded = new Set(["c_ctrl", "methodName", "level", "t", "token"]);
    try {
        const body = typeof $request.body === "string" ? $request.body : "";
        const values = Object.create(null);
        for (const pair of body.split("&")) {
            const index = pair.indexOf("=");
            const key = decodeURIComponent(index < 0 ? pair : pair.slice(0, index));
            const value = decodeURIComponent(index < 0 ? "" : pair.slice(index + 1));
            if (key && !excluded.has(key)) values[key] = value;
        }
        if (!values.c_mmbDevId) throw new Error("Missing device parameter");
        const retained = Object.keys(values).map(key => encodeURIComponent(key) + "=" + encodeURIComponent(values[key])).join("&");
        if ($prefs.setValueForKey(retained, "manmanbuy_val") === false) throw new Error("Local save failed");
        $notify("京东比价", "必要参数已保存于本机", "通知不展示请求体；查询价格仍使用原慢慢买接口。");
    } catch (_) {
        $notify("京东比价", "本机参数未更新", "请检查匹配的慢慢买版本；原请求保持不变。");
    } finally {
        $done({});
    }
})();
