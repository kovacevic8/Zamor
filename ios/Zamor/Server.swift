import Foundation

/// Where the Zamor server is. The default comes from `ZamorServerURL` in Info.plist; the
/// connection screen can change it, and the choice is kept on the device.
enum Server {
    static let storageKey = "serverURL"

    static var bundled: String {
        (Bundle.main.object(forInfoDictionaryKey: "ZamorServerURL") as? String) ?? ""
    }

    /// Accepts "10.0.0.5:3141", "zamor.example" or a full URL. A bare host gets `https`, unless it
    /// is an IP address, `localhost` or a `.local` name, which get `http` (a server on the same Wi-Fi).
    static func normalise(_ input: String) -> URL? {
        var text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return nil }
        if !text.contains("://") {
            let host = text.split(separator: "/").first.map(String.init) ?? text
            let name = host.split(separator: ":").first.map(String.init) ?? host
            let isLocal = name == "localhost" || name.hasSuffix(".local") || name.allSatisfy { $0.isNumber || $0 == "." }
            text = (isLocal ? "http://" : "https://") + text
        }
        guard let url = URL(string: text), let scheme = url.scheme, ["http", "https"].contains(scheme), url.host != nil else {
            return nil
        }
        return url
    }

    /// The first screen: Today (the server sends a signed-out visitor to log in).
    static func start(for base: URL) -> URL {
        base.appendingPathComponent("today")
    }
}
