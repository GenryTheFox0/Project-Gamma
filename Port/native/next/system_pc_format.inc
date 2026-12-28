// The Windows formatter receives values by value, never a pointer to a CPU
// register bank. Variadic integer, string and double slots are 64 bits.
// A list stored in the title's memory needs only its first byte address.
class FormatValues {
    uint64_t words_[8]{};
    uint32_t next_ = 0, count_ = 0;
    uint32_t tail_;
public:
    explicit FormatValues(uint32_t tail) : tail_(tail) {}
    FormatValues(uint32_t tail, std::initializer_list<uint64_t> prefix)
        : count_(uint32_t(prefix.size())), tail_(tail) {
        std::copy(prefix.begin(), prefix.end(), words_);
    }
    uint64_t Next() {
        if (next_ < count_) return words_[next_++];
        const auto value = R64(tail_);
        tail_ += kStackSlot;
        return value;
    }
};
