import AVFoundation
import Speech
import WebKit

/// Dictation for the web view, which has no Web Speech API: the phone's own speech recognition,
/// offered to the page as the message handler `zamorSpeech` (see `frontend/src/lib/speech.ts`).
///
/// Page -> app: `{ action: "start", lang }`, `{ action: "stop" }`, `{ action: "cancel" }`.
/// App -> page: `window.__zamorSpeech({ type: "partial" | "final", text })`,
/// `{ type: "level", level }` (0...1, the microphone level for the wave), `{ type: "error", message }`,
/// `{ type: "end" }`. Recognition runs on the phone when the language supports it; the audio
/// never goes to the Zamor server, only the text the athlete then sends.
final class SpeechBridge: NSObject, WKScriptMessageHandler {
    static let name = "zamorSpeech"

    weak var webView: WKWebView?
    /// Only pages of this origin may use the microphone bridge.
    var allowedHost: String?

    private let engine = AVAudioEngine()
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?
    private var running = false
    private var lastLevelSent = Date.distantPast

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame,
              message.frameInfo.securityOrigin.host == allowedHost,
              let body = message.body as? [String: Any],
              let action = body["action"] as? String else { return }
        switch action {
        case "start": start(language: body["lang"] as? String)
        case "stop": stop()
        case "cancel": finish(sendEnd: false)
        default: break
        }
    }

    private func start(language: String?) {
        guard !running else { return }
        SFSpeechRecognizer.requestAuthorization { [weak self] speech in
            guard speech == .authorized else {
                self?.fail("Speech recognition is turned off for Zamor. You can turn it on in Settings.")
                return
            }
            AVAudioApplication.requestRecordPermission { granted in
                DispatchQueue.main.async {
                    guard granted else {
                        self?.fail("The microphone is turned off for Zamor. You can turn it on in Settings.")
                        return
                    }
                    self?.begin(language: language)
                }
            }
        }
    }

    private func begin(language: String?) {
        let locale = Locale(identifier: language ?? Locale.current.identifier)
        guard let recognizer = SFSpeechRecognizer(locale: locale) ?? SFSpeechRecognizer(), recognizer.isAvailable else {
            fail("Speech recognition isn't available right now.")
            return
        }
        do {
            let session = AVAudioSession.sharedInstance()
            try session.setCategory(.record, mode: .measurement, options: .duckOthers)
            try session.setActive(true, options: .notifyOthersOnDeactivation)

            let request = SFSpeechAudioBufferRecognitionRequest()
            request.shouldReportPartialResults = true
            request.addsPunctuation = true
            if recognizer.supportsOnDeviceRecognition { request.requiresOnDeviceRecognition = true }
            self.request = request

            let input = engine.inputNode
            let format = input.outputFormat(forBus: 0)
            input.removeTap(onBus: 0)
            input.installTap(onBus: 0, bufferSize: 1024, format: format) { [weak self] buffer, _ in
                request.append(buffer)
                self?.reportLevel(of: buffer)
            }
            engine.prepare()
            try engine.start()
            running = true

            task = recognizer.recognitionTask(with: request) { [weak self] result, error in
                DispatchQueue.main.async {
                    guard let self, self.running || result != nil else { return }
                    if let result {
                        self.send(["type": result.isFinal ? "final" : "partial", "text": result.bestTranscription.formattedString])
                        if result.isFinal { self.finish(sendEnd: true) }
                    } else if error != nil {
                        // Silence or a cut-off ends the turn; what was heard so far is already on the page.
                        self.finish(sendEnd: true)
                    }
                }
            }
        } catch {
            fail("The microphone couldn't be started.")
        }
    }

    /// The athlete tapped stop: close the audio so the recogniser delivers its final text, then end.
    private func stop() {
        guard running else { return }
        engine.stop()
        engine.inputNode.removeTap(onBus: 0)
        request?.endAudio()
        // If no final result arrives (nothing was said), end anyway.
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in
            if self?.running == true { self?.finish(sendEnd: true) }
        }
    }

    private func finish(sendEnd: Bool) {
        let wasRunning = running
        running = false
        if engine.isRunning { engine.stop() }
        engine.inputNode.removeTap(onBus: 0)
        request?.endAudio()
        request = nil
        task?.cancel()
        task = nil
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        if sendEnd && wasRunning { send(["type": "end"]) }
    }

    private func fail(_ message: String) {
        DispatchQueue.main.async {
            self.finish(sendEnd: false)
            self.send(["type": "error", "message": message])
        }
    }

    /// Root-mean-square of the buffer as 0...1, at most about 20 times a second.
    private func reportLevel(of buffer: AVAudioPCMBuffer) {
        guard let samples = buffer.floatChannelData?[0], buffer.frameLength > 0 else { return }
        let now = Date()
        guard now.timeIntervalSince(lastLevelSent) > 0.05 else { return }
        lastLevelSent = now
        var sum: Float = 0
        for index in 0..<Int(buffer.frameLength) { sum += samples[index] * samples[index] }
        let rms = (sum / Float(buffer.frameLength)).squareRoot()
        // Speech sits around -40...-10 dB: map that range to 0...1.
        let decibels = 20 * log10(max(rms, 0.000_01))
        let level = max(0, min(1, (decibels + 45) / 35))
        DispatchQueue.main.async { self.send(["type": "level", "level": Double(level)]) }
    }

    private func send(_ event: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: event),
              let json = String(data: data, encoding: .utf8) else { return }
        webView?.evaluateJavaScript("window.__zamorSpeech && window.__zamorSpeech(\(json));", completionHandler: nil)
    }
}
