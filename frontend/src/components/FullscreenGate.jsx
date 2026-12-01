export default function FullscreenGate({ onEnter }) {
  return (
    <div className="rounded-2xl border border-border bg-white p-6 text-center shadow-[0_10px_30px_-24px_rgba(20,22,43,0.25)]">
      <h1 className="font-display text-xl font-bold text-ink">Continue in fullscreen</h1>
      <p className="mt-2 text-sm text-[#4A4D68]">This test runs in fullscreen. Click below to continue.</p>
      <button
        onClick={onEnter}
        className="mt-6 rounded-lg bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110"
      >
        Enter fullscreen
      </button>
    </div>
  )
}