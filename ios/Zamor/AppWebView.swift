import SwiftUI
import UIKit
import WebKit

/// Hosts the Zamor app. Same-origin pages stay inside; anything else opens in Safari. The auth
/// cookie lives in the default (persistent) website data store, so the athlete stays signed in.
struct AppWebView: UIViewRepresentable {
    let baseURL: URL
    let reloadToken: Int
    let onPhase: (RootView.Phase) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        configuration.allowsInlineMediaPlayback = true
        configuration.applicationNameForUserAgent = "ZamorApp/1.0"

        // Dictation: the page talks to the phone's speech recognition through `SpeechBridge`.
        let speech = context.coordinator.speech
        speech.allowedHost = baseURL.host
        configuration.userContentController.add(speech, name: SpeechBridge.name)

        let webView = WKWebView(frame: .zero, configuration: configuration)
        speech.webView = webView
        webView.navigationDelegate = context.coordinator
        webView.uiDelegate = context.coordinator
        webView.allowsBackForwardNavigationGestures = true
        // The app paints its own canvas edge to edge and pads for the safe areas itself
        // (`viewport-fit=cover`, `env(safe-area-inset-*)`).
        webView.isOpaque = false
        webView.backgroundColor = Theme.canvasUI
        webView.scrollView.backgroundColor = Theme.canvasUI
        webView.scrollView.contentInsetAdjustmentBehavior = .never
        webView.scrollView.keyboardDismissMode = .interactive
        webView.underPageBackgroundColor = Theme.canvasUI

        let refresh = UIRefreshControl()
        refresh.tintColor = UIColor(Theme.warm)
        refresh.addTarget(context.coordinator, action: #selector(Coordinator.refresh(_:)), for: .valueChanged)
        webView.scrollView.refreshControl = refresh

        context.coordinator.load(in: webView)
        return webView
    }

    func updateUIView(_ webView: WKWebView, context: Context) {
        context.coordinator.parent = self
        context.coordinator.speech.allowedHost = baseURL.host
        if context.coordinator.loaded != Coordinator.Loaded(base: baseURL, token: reloadToken) {
            context.coordinator.load(in: webView)
        }
    }

    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        struct Loaded: Equatable {
            let base: URL
            let token: Int
        }

        var parent: AppWebView
        var loaded: Loaded?
        let speech = SpeechBridge()

        init(_ parent: AppWebView) { self.parent = parent }

        func load(in webView: WKWebView) {
            loaded = Loaded(base: parent.baseURL, token: parent.reloadToken)
            parent.onPhase(.loading)
            var request = URLRequest(url: Server.start(for: parent.baseURL))
            request.timeoutInterval = 15
            webView.load(request)
        }

        @objc func refresh(_ control: UIRefreshControl) {
            (control.superview?.superview as? WKWebView ?? control.superview as? WKWebView)?.reload()
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { control.endRefreshing() }
        }

        private func sameOrigin(_ url: URL) -> Bool {
            url.scheme == parent.baseURL.scheme && url.host == parent.baseURL.host && url.port == parent.baseURL.port
        }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
            guard let url = action.request.url else { return .cancel }
            if sameOrigin(url) || url.scheme == "about" || url.scheme == "blob" { return .allow }
            // Another site (a provider's consent page, a link in the legal pages), mail or phone: outside the app.
            if action.targetFrame?.isMainFrame ?? true {
                await UIApplication.shared.open(url)
                return .cancel
            }
            return .allow
        }

        /// `target="_blank"` links have no frame to open in: load them here, or hand them to Safari.
        func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            if let url = action.request.url {
                if sameOrigin(url) { webView.load(action.request) } else { UIApplication.shared.open(url) }
            }
            return nil
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            parent.onPhase(.ready)
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            report(error)
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            report(error)
        }

        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
            webView.reload()
        }

        private func report(_ error: Error) {
            let code = (error as NSError).code
            // A navigation replaced by another one is not a failure.
            if code == NSURLErrorCancelled || code == 102 { return }
            let host = parent.baseURL.host ?? "the server"
            let message: String
            switch code {
            case NSURLErrorNotConnectedToInternet:
                message = "This phone is offline."
            case NSURLErrorTimedOut, NSURLErrorCannotConnectToHost, NSURLErrorCannotFindHost, NSURLErrorNetworkConnectionLost:
                message = "The server at \(host) didn't answer. Check that it is running and that this phone is on the same network."
            default:
                message = "Zamor couldn't be opened from \(host)."
            }
            parent.onPhase(.failed(message))
        }

        // JavaScript dialogs the app may raise (confirm before leaving, alerts).
        func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo) async {
            await present(webView, message: message, cancel: false)
        }

        func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo) async -> Bool {
            await present(webView, message: message, cancel: true)
        }

        @MainActor
        @discardableResult
        private func present(_ webView: WKWebView, message: String, cancel: Bool) async -> Bool {
            await withCheckedContinuation { continuation in
                let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
                if cancel {
                    alert.addAction(UIAlertAction(title: "Cancel", style: .cancel) { _ in continuation.resume(returning: false) })
                }
                alert.addAction(UIAlertAction(title: "OK", style: .default) { _ in continuation.resume(returning: true) })
                guard let presenter = webView.window?.rootViewController else {
                    continuation.resume(returning: !cancel)
                    return
                }
                presenter.present(alert, animated: true)
            }
        }
    }
}
