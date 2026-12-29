// The frame of the redesigned UI: the parts every screen is put together
// from. Props in, events out; the views connect them to the session.

export { Caption, Display, PlotBar, type DisplayProps } from "./Display/Display";
export { Drawing, type Draw, type Size } from "./Drawing/Drawing";
export { Frame, Work, type FrameProps, type WorkProps } from "./Frame/Frame";
export { HazardPrompt, type HazardPromptProps } from "./HazardPrompt/HazardPrompt";
export { besideQuestion, circuitOutput, drawnOutput, edgeOf, type Edge, type Output } from "./output";
export { Rail, type RailEntry, type RailGroup, type RailProps } from "./Rail/Rail";
export { Reported, type ReportedItem, type ReportedProps } from "./Reported/Reported";
export { FileLine, ResultCard, type ResultCardProps } from "./ResultCard/ResultCard";
export { RunBar, type Fact, type RunBarProps } from "./RunBar/RunBar";
export { Failed, LostContact } from "./RunNotices/RunNotices";
export type { FailedProps, LostContactProps } from "./RunNotices/RunNotices";
export { AskedStrip, type AskedStripProps } from "./SettingsStrip/AskedStrip";
export { SampleField, type SampleFieldProps } from "./SettingsStrip/SampleField";
export { SettingsStrip, type SettingsStripProps, type StartReason } from "./SettingsStrip/SettingsStrip";
export { TodaysSamples, type Compare, type TodaysSample, type TodaysSamplesProps } from "./TodaysSamples/TodaysSamples";
