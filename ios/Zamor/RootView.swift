import SwiftUI

/// Shows the app, or the connection screen when the server cannot be reached.
struct RootView: View {
    @AppStorage(Server.storageKey) private var storedServer = ""
    @State private var phase: Phase = .loading
    @State private var reloadToken = 0

    enum Phase: Equatable {
        case loading
        case ready
        case failed(String)
    }

    private var baseURL: URL? {
        Server.normalise(storedServer.isEmpty ? Server.bundled : storedServer)
    }

    var body: some View {
        ZStack {
            AmbientBackground()

            if let baseURL {
                AppWebView(baseURL: baseURL, reloadToken: reloadToken) { phase = $0 }
                    .ignoresSafeArea()
                    .opacity(phase == .ready ? 1 : 0)
                    .animation(.easeOut(duration: 0.35), value: phase)
            }

            switch phase {
            case .ready:
                EmptyView()
            case .loading where baseURL != nil:
                LaunchView()
            default:
                ConnectView(
                    address: storedServer.isEmpty ? Server.bundled : storedServer,
                    message: failureMessage
                ) { address in
                    storedServer = address
                    phase = .loading
                    reloadToken += 1
                }
            }
        }
    }

    private var failureMessage: String? {
        if case let .failed(message) = phase { return message }
        return baseURL == nil ? "Enter the address of your Zamor server." : nil
    }
}

/// While the first screen loads: the mark, breathing (VITAL "Mic / record button").
struct LaunchView: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var pulse = false

    var body: some View {
        VStack(spacing: 18) {
            ZStack {
                Circle()
                    .stroke(Theme.warm.opacity(pulse ? 0 : 0.55), lineWidth: 2)
                    .frame(width: 84, height: 84)
                    .scaleEffect(pulse ? 1.35 : 1)
                Circle()
                    .fill(Theme.glassFill)
                    .overlay(Circle().strokeBorder(Theme.glassBorder, lineWidth: 1))
                    .frame(width: 84, height: 84)
                ZetaMark().frame(width: 40, height: 40)
            }
            Text("Zamor")
                .font(.system(size: 30, weight: .light))
                .tracking(-1)
                .foregroundStyle(Theme.text)
            MonoLabel(text: "Opening your week")
        }
        .onAppear {
            guard !reduceMotion else { return }
            withAnimation(.easeOut(duration: 2.4).repeatForever(autoreverses: false)) { pulse = true }
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("Zamor is opening")
    }
}

/// The connection screen, in the VITAL look: a display title, one glass tile, one light pill button.
struct ConnectView: View {
    @State var address: String
    let message: String?
    let onConnect: (String) -> Void
    @FocusState private var focused: Bool

    private var valid: Bool { Server.normalise(address) != nil }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                HStack(spacing: 8) {
                    ZetaMark().frame(width: 22, height: 22)
                    Text("Zamor").font(.system(size: 17, weight: .semibold)).foregroundStyle(Theme.text)
                }
                .padding(.top, 8)

                VStack(alignment: .leading, spacing: 10) {
                    HStack(spacing: 8) {
                        Circle().fill(Theme.warm).frame(width: 6, height: 6)
                        MonoLabel(text: "Not connected")
                    }
                    (Text("Can't reach ").fontWeight(.light) + Text("Zamor").fontWeight(.medium))
                        .font(.system(size: 40))
                        .tracking(-1.8)
                        .foregroundStyle(Theme.text)
                    Text(message ?? "Check the connection and try again.")
                        .font(.system(size: 15))
                        .foregroundStyle(Theme.textMuted)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(.top, 40)

                GlassTile {
                    VStack(alignment: .leading, spacing: 12) {
                        MonoLabel(text: "Server address")
                        TextField("", text: $address, prompt: Text("zamor.example or 10.0.0.5:3141").foregroundColor(Theme.text.opacity(0.4)))
                            .font(.system(size: 17))
                            .foregroundStyle(Theme.text)
                            .tint(Theme.cool)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .keyboardType(.URL)
                            .submitLabel(.go)
                            .focused($focused)
                            .onSubmit { if valid { onConnect(address) } }
                            .frame(minHeight: 44)
                            .accessibilityLabel("Server address")
                        Rectangle().fill(Color.white.opacity(0.08)).frame(height: 1)
                        Text("On the same Wi-Fi as the computer running Zamor, use the address it shows.")
                            .font(.system(size: 13))
                            .foregroundStyle(Theme.textMuted)
                    }
                }

                Button {
                    focused = false
                    onConnect(address)
                } label: {
                    HStack(spacing: 8) {
                        Text("Try again").font(.system(size: 16, weight: .medium))
                        Image(systemName: "arrow.right").font(.system(size: 14, weight: .medium))
                    }
                    .foregroundStyle(Theme.canvas)
                    .frame(maxWidth: .infinity, minHeight: 54)
                    .background(Theme.text.opacity(valid ? 1 : 0.5))
                    .clipShape(Capsule())
                }
                .disabled(!valid)
                .buttonStyle(PressScale())
            }
            .padding(.horizontal, 20)
            .padding(.bottom, 40)
        }
        .scrollDismissesKeyboard(.interactively)
    }
}

/// Press: scale to 0.97 (VITAL section 4).
struct PressScale: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.97 : 1)
            .animation(.easeOut(duration: 0.15), value: configuration.isPressed)
    }
}

#Preview("Connect") {
    ZStack {
        AmbientBackground()
        ConnectView(address: "10.0.0.5:3141", message: "The server at 10.0.0.5 didn't answer.") { _ in }
    }
}

#Preview("Launch") {
    ZStack {
        AmbientBackground()
        LaunchView()
    }
}
