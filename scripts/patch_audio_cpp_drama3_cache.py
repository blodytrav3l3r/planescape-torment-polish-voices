"""Apply the project-owned Drama 3 reference-cache patch to the pinned audio.cpp checkout."""
from __future__ import annotations

import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".tools" / "audio-cpp"
PATCH_ASSETS = ROOT / "scripts" / "audio-cpp-patches"


def replace_once(path: Path, old: str, new: str, marker: str) -> None:
    content = path.read_text(encoding="utf-8")
    if marker in content:
        return
    if old not in content:
        raise RuntimeError(f"Patch anchor not found in {path.relative_to(ROOT)}")
    path.write_text(content.replace(old, new, 1), encoding="utf-8", newline="\n")


def main() -> None:
    generator_header = SOURCE / "include/engine/community_models/fish_drama3/generator.h"
    generator_source = SOURCE / "src/community_models/fish_drama3/generator.cpp"
    cmake_file = SOURCE / "CMakeLists.txt"

    replace_once(
        generator_header,
        '#include "engine/community_models/fish_drama3/prompt.h"\n',
        '#include "engine/community_models/fish_drama3/prompt.h"\n'
        '#include "engine/community_models/fish_drama3/reference_cache.h"\n',
        '"engine/community_models/fish_drama3/reference_cache.h"',
    )
    replace_once(
        generator_header,
        "    std::optional<runtime::AudioBuffer> cached_reference_audio_;\n"
        "    codecs::FishDacCodes cached_reference_codes_;",
        "    ReferenceAudioCache reference_audio_cache_;",
        "    ReferenceAudioCache reference_audio_cache_;",
    )
    old_encode = """codecs::FishDacCodes Drama3Generator::encode_reference(const runtime::AudioBuffer & audio) {
    if (cached_reference_audio_ && cached_reference_audio_->sample_rate == audio.sample_rate &&
        cached_reference_audio_->channels == audio.channels && cached_reference_audio_->samples == audio.samples) {
        return cached_reference_codes_;
    }
    auto result = codec_->encode_codes(audio);
    codec_->release_encode_graph();
    validate_drama3_codes(result, assets_->tower.codebook_size);
    // Keep one short reference in host memory. Exact waveform equality avoids
    // stale path-based hits when an uploaded file is replaced or re-decoded.
    constexpr size_t max_cached_samples = 44100 * 30;
    if (audio.samples.size() <= max_cached_samples) {
        cached_reference_audio_ = audio;
        cached_reference_codes_ = result;
    } else {
        cached_reference_audio_.reset();
        cached_reference_codes_ = {};
    }
    return result;
}"""
    new_encode = """codecs::FishDacCodes Drama3Generator::encode_reference(const runtime::AudioBuffer & audio) {
    if (auto cached = reference_audio_cache_.find(audio)) return std::move(*cached);
    auto result = codec_->encode_codes(audio);
    codec_->release_encode_graph();
    validate_drama3_codes(result, assets_->tower.codebook_size);
    // Keep several references, including long project samples, in host memory.
    // Exact waveform equality prevents stale path-based hits when files change.
    reference_audio_cache_.store(audio, result);
    return result;
}"""
    replace_once(generator_source, old_encode, new_encode, "reference_audio_cache_.find(audio)")
    replace_once(
        cmake_file,
        "            add_engine_unittest(fish_drama3_codec_source_test tests/community_models/fish_drama3/codec_source_test.cpp)\n"
        "            add_test(NAME fish_drama3_codec_source_test COMMAND fish_drama3_codec_source_test)\n",
        "            add_engine_unittest(fish_drama3_codec_source_test tests/community_models/fish_drama3/codec_source_test.cpp)\n"
        "            add_test(NAME fish_drama3_codec_source_test COMMAND fish_drama3_codec_source_test)\n"
        "            add_engine_unittest(fish_drama3_reference_cache_test tests/community_models/fish_drama3/reference_cache_test.cpp)\n"
        "            add_test(NAME fish_drama3_reference_cache_test COMMAND fish_drama3_reference_cache_test)\n",
        "fish_drama3_reference_cache_test",
    )

    for relative_path in (
        "include/engine/community_models/fish_drama3/reference_cache.h",
        "tests/community_models/fish_drama3/reference_cache_test.cpp",
    ):
        source = PATCH_ASSETS / Path(relative_path).name
        target = SOURCE / relative_path
        if not target.is_file() or source.read_bytes() != target.read_bytes():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


if __name__ == "__main__":
    main()
