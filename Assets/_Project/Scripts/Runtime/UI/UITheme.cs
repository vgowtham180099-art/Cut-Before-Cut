using UnityEngine;

namespace CutBeforeYouCut.UI
{
    /// <summary>Light professional palette shared with the web portal (see backend/app/static/css/theme.css).</summary>
    public static class UITheme
    {
        public static readonly Color Panel = new(0.97f, 0.98f, 0.99f, 0.96f);
        public static readonly Color Border = new(0.80f, 0.84f, 0.89f, 1f);
        public static readonly Color Text = new(0.10f, 0.15f, 0.20f, 1f);
        public static readonly Color Muted = new(0.36f, 0.42f, 0.50f, 1f);
        public static readonly Color Primary = new(0.043f, 0.361f, 0.671f, 1f);       // #0b5cab
        public static readonly Color PrimaryHover = new(0.86f, 0.92f, 0.98f, 1f);
        public static readonly Color PrimaryPressed = new(0.72f, 0.84f, 0.95f, 1f);
        public static readonly Color Warning = new(0.71f, 0.28f, 0.03f, 1f);          // #b54708
        public static readonly Color WarningBg = new(1f, 0.96f, 0.88f, 1f);
        public static readonly Color Control = new(0.88f, 0.91f, 0.95f, 1f);

        /// <summary>Hex (no #) for TextMeshPro rich text.</summary>
        public const string MutedHex = "5B6B7F";
        public const string WarnHex = "B54708";
        public const string PrimaryHex = "0B5CAB";
    }
}
