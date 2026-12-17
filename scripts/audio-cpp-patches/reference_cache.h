#pragma once

#include "engine/framework/codecs/fish_dac_codec_runtime.h"
#include "engine/framework/runtime/session.h"

#include <algorithm>
#include <deque>
#include <optional>
#include <utility>

namespace engine::models::fish_drama3 {

class ReferenceAudioCache {
public:
    explicit ReferenceAudioCache(size_t capacity = 4, size_t max_samples = 44100u * 120u)
        : capacity_(capacity), max_samples_(max_samples) {}

    std::optional<codecs::FishDacCodes> find(const runtime::AudioBuffer & audio) {
        const auto found = std::find_if(entries_.begin(), entries_.end(), [&](const Entry & entry) {
            return entry.audio.sample_rate == audio.sample_rate &&
                entry.audio.channels == audio.channels && entry.audio.samples == audio.samples;
        });
        if (found == entries_.end()) return std::nullopt;
        auto codes = found->codes;
        auto entry = std::move(*found);
        entries_.erase(found);
        entries_.push_front(std::move(entry));
        return codes;
    }

    void store(runtime::AudioBuffer audio, codecs::FishDacCodes codes) {
        if (capacity_ == 0 || audio.samples.size() > max_samples_) return;
        const auto found = std::find_if(entries_.begin(), entries_.end(), [&](const Entry & entry) {
            return entry.audio.sample_rate == audio.sample_rate &&
                entry.audio.channels == audio.channels && entry.audio.samples == audio.samples;
        });
        if (found != entries_.end()) entries_.erase(found);
        entries_.push_front({std::move(audio), std::move(codes)});
        while (entries_.size() > capacity_) entries_.pop_back();
    }

private:
    struct Entry {
        runtime::AudioBuffer audio;
        codecs::FishDacCodes codes;
    };

    size_t capacity_;
    size_t max_samples_;
    std::deque<Entry> entries_;
};

}  // namespace engine::models::fish_drama3
