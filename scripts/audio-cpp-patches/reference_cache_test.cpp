#include "engine/community_models/fish_drama3/reference_cache.h"

#include <iostream>
#include <stdexcept>
#include <vector>

namespace {

void require(bool condition, const char * message) {
    if (!condition) throw std::runtime_error(message);
}

engine::runtime::AudioBuffer audio(float value, size_t samples = 44100) {
    return {44100, 1, std::vector<float>(samples, value)};
}

engine::codecs::FishDacCodes codes(int32_t value) {
    return {{value}, 1, 1};
}

}  // namespace

int main() {
    try {
        using engine::models::fish_drama3::ReferenceAudioCache;
        ReferenceAudioCache cache(2, 44100u * 120u);
        const auto dakkon = audio(0.1F);
        const auto narrator = audio(0.2F, 44100u * 82u);
        const auto annan = audio(0.3F);

        cache.store(dakkon, codes(1));
        cache.store(narrator, codes(2));
        const auto dakkon_codes = cache.find(dakkon);
        const auto narrator_codes = cache.find(narrator);
        require(dakkon_codes && dakkon_codes->codes.front() == 1, "short reference cache lookup failed");
        require(narrator_codes && narrator_codes->codes.front() == 2, "long reference cache lookup failed");
        cache.store(annan, codes(3));
        require(!cache.find(dakkon), "least recently used reference was not evicted");
        const auto retained_narrator_codes = cache.find(narrator);
        require(retained_narrator_codes && retained_narrator_codes->codes.front() == 2,
                "long reference should remain cached");

        std::cout << "Drama 3 reference cache test passed\n";
        return 0;
    } catch (const std::exception & error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
