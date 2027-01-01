/* ARay Studio download platform matching — shared by the homepage entries,
   the /download page, and the Node unit tests. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.ARayDownload = factory();
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  var DESKTOP_PLATFORMS = ["macos", "windows"];

  function detectPlatform(userAgent, navigatorPlatform) {
    var ua = String(userAgent || "");
    var platform = String(navigatorPlatform || "");

    if (/iPhone|iPad|iPod/i.test(ua) || /^(iPhone|iPad|iPod)$/i.test(platform)) return "ios";
    if (/Android/i.test(ua)) return "android";
    if (/Windows NT/i.test(ua) || /^Win(32|64)?$/i.test(platform) || /^Windows/i.test(platform)) return "windows";
    if (/Macintosh|Mac OS X/i.test(ua) || /^Mac/i.test(platform)) return "macos";
    return "unknown";
  }

  function isDesktop(platform) {
    return DESKTOP_PLATFORMS.indexOf(platform) !== -1;
  }

  // A manual choice always wins; mobile and unknown user agents never get an
  // automatic pick (so nothing is highlighted or downloaded on their behalf).
  function resolveSelection(detected, manual) {
    if (isDesktop(manual)) return manual;
    if (isDesktop(detected)) return detected;
    return null;
  }

  function platformLabel(platform) {
    if (platform === "macos") return "macOS";
    if (platform === "windows") return "Windows";
    if (platform === "ios") return "iOS";
    if (platform === "android") return "Android";
    return "未知系统";
  }

  // Fail closed: a platform is only downloadable when the manifest marks it
  // "available" AND it carries a download URL. Anything else renders as
  // coming soon with no download button.
  function getPlatformState(platform, manifest) {
    var data = (manifest && manifest.platforms && manifest.platforms[platform]) || {};
    var name = data.name || platformLabel(platform);
    var available = data.status === "available" &&
      typeof data.downloadUrl === "string" &&
      data.downloadUrl.length > 0;

    return {
      platform: platform,
      name: name,
      version: data.version || null,
      status: available ? "available" : "coming_soon",
      requirements: Array.isArray(data.requirements) ? data.requirements.slice() : [],
      downloadUrl: available ? data.downloadUrl : null,
      downloadLabel: data.downloadLabel || ("下载 " + name),
      checksumUrl: available && data.checksumUrl ? data.checksumUrl : null,
      updateChannel: data.updateChannel || "",
      notice: data.notice || "",
      smartScreenNotice: data.smartScreenNotice || "",
      comingSoonNotice: data.comingSoonNotice || ""
    };
  }

  // What a homepage download entry should do for the detected platform.
  function resolveEntry(options) {
    var detected = (options && options.detected) || "unknown";
    var manifest = (options && options.manifest) || null;
    var page = (options && options.downloadPage) || "download/";
    var macFallback = (options && options.macosFallback) ||
      "https://github.com/nexsjournal/aray-studio-site/releases/latest";

    if (detected === "macos") {
      var mac = manifest ? getPlatformState("macos", manifest) : null;
      return {
        platform: "macos",
        action: "download",
        href: (mac && mac.downloadUrl) || macFallback,
        label: (mac && mac.downloadLabel) || "下载 for macOS"
      };
    }

    if (detected === "windows") {
      var win = getPlatformState("windows", manifest);
      if (win.status === "available") {
        return { platform: "windows", action: "download", href: win.downloadUrl, label: win.downloadLabel };
      }
      return { platform: "windows", action: "details", href: page + "#windows", label: "Windows 版即将开放" };
    }

    return { platform: detected, action: "choose", href: page, label: "选择下载平台" };
  }

  return {
    DESKTOP_PLATFORMS: DESKTOP_PLATFORMS,
    detectPlatform: detectPlatform,
    isDesktop: isDesktop,
    resolveSelection: resolveSelection,
    platformLabel: platformLabel,
    getPlatformState: getPlatformState,
    resolveEntry: resolveEntry
  };
});
