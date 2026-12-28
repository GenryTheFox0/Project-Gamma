#pragma once
#include <array>
#include <cstdint>
#include <vector>
#include <string>
namespace gamma_data {
// Metadata the Windows player actually consumes. Resource ranges refer to
// the single mapped data view. There is no loader, executable image, section
// collection, optional header or image patch API on the runtime type.
struct Resource {std::string name;uint32_t va,size;};
struct Variable {uint32_t record;uint16_t ordinal;};
struct Namespace {std::string name;std::vector<Variable> variables;};
struct LocalTemplate {uint32_t slots,raw_data,data_size,raw_size;};
struct DesktopTitle {
    uint32_t title_id{},base{},entry{},stack_size{},pdata{},pdata_size{},length{};
    LocalTemplate tls{};
    std::array<uint8_t,24> id{};
    std::vector<uint32_t> exception_handlers;
    std::vector<Namespace> bindings;
    std::vector<Resource> resources;
};
inline DesktopTitle active;
}
namespace kernel {void SetupWindowsServices(const gamma_data::DesktopTitle&);}
