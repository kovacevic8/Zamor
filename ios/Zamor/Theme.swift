import SwiftUI
import UIKit

/// The VITAL tokens used by the native screens (design/vital/tokens/tokens.css).
enum Theme {
    /// App canvas `#0A110E`.
    static let canvas = Color(red: 10 / 255, green: 17 / 255, blue: 14 / 255)
    static let canvasUI = UIColor(red: 10 / 255, green: 17 / 255, blue: 14 / 255, alpha: 1)
    /// Primary text and light surfaces `#F2EFE9`.
    static let text = Color(red: 242 / 255, green: 239 / 255, blue: 233 / 255)
    static let textMuted = Color(red: 242 / 255, green: 239 / 255, blue: 233 / 255).opacity(0.64)
    /// Peach `#FF9F6E` (effort, load, the record button) and mint `#8FE3B9` (time, synced, focus).
    static let warm = Color(red: 255 / 255, green: 159 / 255, blue: 110 / 255)
    static let cool = Color(red: 143 / 255, green: 227 / 255, blue: 185 / 255)
    static let glassFill = Color.white.opacity(0.06)
    static let glassBorder = Color.white.opacity(0.10)
}

/// The Zamor mark: a lower-case Greek zeta as one rounded stroke, in peach (the same path as
/// `frontend/src/components/site/ZetaMark.tsx`, on a 24-unit grid).
struct ZetaMark: View {
    var body: some View {
        GeometryReader { proxy in
            let u = min(proxy.size.width, proxy.size.height) / 24
            let p = { (x: CGFloat, y: CGFloat) in CGPoint(x: x * u, y: y * u) }
            Path { path in
                path.move(to: p(7.25, 4.5))
                path.addLine(to: p(16.75, 4.5))
                path.addCurve(to: p(8, 13.4), control1: p(13, 7.2), control2: p(8, 10.2))
                path.addCurve(to: p(12, 16.3), control1: p(8, 15.6), control2: p(9.8, 16.3))
                path.addLine(to: p(13.6, 16.3))
                path.addCurve(to: p(16.6, 18.7), control1: p(15.4, 16.3), control2: p(16.6, 17.3))
                path.addCurve(to: p(14.7, 21), control1: p(16.6, 19.8), control2: p(15.9, 20.6))
            }
            .stroke(Theme.warm, style: StrokeStyle(lineWidth: 2.3 * u, lineCap: .round, lineJoin: .round))
        }
        .aspectRatio(1, contentMode: .fit)
        .accessibilityHidden(true)
    }
}

/// VITAL rule 1, "the background is never flat": the canvas lit from above in peach, drifting slowly.
struct AmbientBackground: View {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var drift = false

    var body: some View {
        ZStack {
            Theme.canvas
            RadialGradient(
                colors: [Theme.warm.opacity(0.42), Theme.warm.opacity(0.12), .clear],
                center: UnitPoint(x: 0.5, y: -0.05),
                startRadius: 0,
                endRadius: 520
            )
            .scaleEffect(drift ? 1.08 : 1)
            .offset(x: drift ? -12 : 0, y: drift ? 8 : 0)
            .blur(radius: 40)
        }
        .ignoresSafeArea()
        .onAppear {
            guard !reduceMotion else { return }
            withAnimation(.easeInOut(duration: 26).repeatForever(autoreverses: true)) { drift = true }
        }
        .accessibilityHidden(true)
    }
}

/// A frosted tile: glass fill, hairline light border, 26pt radius.
struct GlassTile<Content: View>: View {
    @ViewBuilder var content: Content
    var body: some View {
        content
            .padding(20)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.ultraThinMaterial.opacity(0.5))
            .background(Theme.glassFill)
            .clipShape(RoundedRectangle(cornerRadius: 26, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 26, style: .continuous).strokeBorder(Theme.glassBorder, lineWidth: 1))
    }
}

/// Mono, upper case, spaced labels (VITAL rule 5).
struct MonoLabel: View {
    let text: String
    var color: Color = Theme.text.opacity(0.6)
    var body: some View {
        Text(text.uppercased())
            .font(.system(size: 10.5, weight: .medium, design: .monospaced))
            .tracking(1.3)
            .foregroundStyle(color)
    }
}
