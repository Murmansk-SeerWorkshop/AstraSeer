// Trusted Arena snapshots only. No Battle object, RNG, network or external report parser here.
// Layout follows pvp/rl/observation.py. All Python containers and lengths are checked before
// indexing. memcpy handles immutable byte buffers without assuming alignment or object lifetime.
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <array>
#include <cmath>
#include <cstring>

namespace {
constexpr int slots = 12, own = 6, entity = 82, skills = 5, move = 19, globals = 31, actions = 14;
constexpr int unit_start = slots;
constexpr int skill_start = unit_start + slots * entity;
constexpr int move_start = skill_start + slots * skills;
constexpr int context_start = move_start + slots * skills * move;
constexpr int mask_start = context_start + globals;
constexpr int width = mask_start + actions;
constexpr int template_width = 1 + entity + skills + skills * move;
static_assert(sizeof(float) == 4 && width == 2241);
using Row = std::array<float, width>;

bool invalid(const char *reason) {
    if (!PyErr_Occurred()) PyErr_SetString(PyExc_ValueError, reason);
    return false;
}

bool tuple_size(PyObject *obj, Py_ssize_t n) {
    return PyTuple_CheckExact(obj) && PyTuple_GET_SIZE(obj) == n;
}

double number(PyObject *obj) {
    if (PyFloat_CheckExact(obj) && std::isfinite(PyFloat_AS_DOUBLE(obj))) return PyFloat_AS_DOUBLE(obj);
    if (PyLong_Check(obj)) return PyLong_AsDouble(obj);
    invalid("expected a number in the internal observation");
    return 0;
}

bool fill_features(PyObject *obj, float *dest, int n) {
    if (!tuple_size(obj, n)) return invalid("invalid feature count");
    for (int i = 0; i < n; ++i) {
        double value = number(PyTuple_GET_ITEM(obj, i));
        if (PyErr_Occurred() || !std::isfinite(value)) return invalid("invalid feature");
        dest[i] = static_cast<float>(value);
    }
    return true;
}

constexpr int resist_count = entity - 31 - 5;

double lookup(PyObject *map, PyObject *key) {
    auto value = PyDict_GetItemWithError(map, key);
    return value ? number(value) : 0;
}

bool write_private(PyObject *data, PyObject *keys, float *row, float *moves) {
    if (!tuple_size(data, 6)) return invalid("invalid private features");
    auto get = [data](int k) { return PyTuple_GET_ITEM(data, k); };
    auto panel = get(0), resist = get(1), pp = get(2), meta = get(3);
    if (!tuple_size(panel, 6) || !PyDict_Check(resist) || !PyDict_Check(pp) ||
        !PyTuple_CheckExact(meta) || PyTuple_GET_SIZE(meta) > skills)
        return invalid("invalid build or PP slots");
    for (int j = 0; j < 6; ++j)
        row[25 + j] = static_cast<float>(number(PyTuple_GET_ITEM(panel, j)) / (j ? 600 : 1200));
    for (int j = 0; j < resist_count; ++j) {
        auto key = PyTuple_GET_ITEM(keys, j);
        if (!PyUnicode_CheckExact(key)) return invalid("invalid resistance key");
        row[31 + j] = static_cast<float>(lookup(resist, key) / 100);
    }
    const double atk = number(get(4)), spa = number(get(5));
    for (int j = 0; j < PyTuple_GET_SIZE(meta); ++j) {
        auto m = PyTuple_GET_ITEM(meta, j);
        if (!tuple_size(m, 3) || !PyLong_CheckExact(PyTuple_GET_ITEM(m, 0)))
            return invalid("invalid move metadata");
        const double cap = number(PyTuple_GET_ITEM(m, 1));
        if (!(cap > 0)) return invalid("invalid PP capacity");
        float *features = moves + j * move;
        if (features[0]) {
            const double proxy = number(PyTuple_GET_ITEM(m, 2));
            features[15] = static_cast<float>(proxy * (features[1] ? spa : atk));
        }
        features[16] = static_cast<float>(lookup(pp, PyTuple_GET_ITEM(m, 0)) / cap);
    }
    return !PyErr_Occurred();
}

bool add_unit(PyObject *unit, PyObject *keys, Row &out, unsigned &seen) {
    if (!tuple_size(unit, 16)) return invalid("invalid unit record");
    auto get = [unit](int k) { return PyTuple_GET_ITEM(unit, k); };
    if (!PyLong_CheckExact(get(0))) return invalid("unit index must be an integer");
    long i = PyLong_AsLong(get(0));
    if (i < 0 || i >= slots || (seen & (1u << i))) return invalid("invalid or duplicate unit index");
    seen |= 1u << i;
    PyObject *blob = get(1);
    if (!PyBytes_CheckExact(blob) || PyBytes_GET_SIZE(blob) != template_width * sizeof(float))
        return invalid("invalid unit template");
    const char *src = PyBytes_AS_STRING(blob);
    auto load = [&src](float *dest, int n) {
        std::memcpy(dest, src, n * sizeof(float));
        src += n * sizeof(float);
    };
    float *row = out.data() + unit_start + i * entity;
    float *ids = out.data() + skill_start + i * skills;
    float *moves = out.data() + move_start + i * skills * move;
    load(&out[i], 1);
    load(row, entity);
    load(ids, skills);
    load(moves, skills * move);

    // Compute in double, as Python does, and round only at the float32 destination.
    auto val = [&get](int k) { return number(get(k)); };
    const double hp = val(3), cap = val(4), last = val(13);
    const double fraction = i < own ? (cap > 0 ? hp / cap : 0) : hp / 10 / 100;
    row[0] = static_cast<float>(val(2));
    row[1] = fraction > 0;
    row[2] = static_cast<float>(fraction);
    row[3] = static_cast<float>(val(5) / 1200);
    row[4] = static_cast<float>(val(6) / 1200);
    row[7] = static_cast<float>(val(10));
    row[8] = static_cast<float>(val(11));
    row[9] = static_cast<float>(val(12) / 5);
    auto stages = get(14);
    if (!tuple_size(stages, 6)) return invalid("invalid stages");
    for (int j = 0; j < 6; ++j)
        row[19 + j] = static_cast<float>(number(PyTuple_GET_ITEM(stages, j)) / 6);
    if (i < own) {
        row[12] = static_cast<float>(cap > 0 ? val(7) / cap : 0);
        row[13] = static_cast<float>(val(8) / 600);
        row[14] = static_cast<float>(val(9) / 600);
        row[entity - 3] = cap > 0;
        if (!write_private(get(15), keys, row, moves)) return false;
    } else if (get(15) != Py_None) {
        return invalid("opponent data must be public");
    }
    if (last) {
        for (int j = 0; j < skills; ++j) moves[j * move + 17] = ids[j] == last;
    }
    return !PyErr_Occurred();
}

bool write_side(PyObject *side, PyObject *keys, char *dest) {
    if (!tuple_size(side, 3)) return invalid("invalid side");
    auto units = PyTuple_GET_ITEM(side, 0);
    if (!PyTuple_CheckExact(units) || PyTuple_GET_SIZE(units) > slots)
        return invalid("invalid team size");
    Row row{};
    unsigned seen = 0;
    for (int i = 0; i < PyTuple_GET_SIZE(units); ++i) {
        if (!add_unit(PyTuple_GET_ITEM(units, i), keys, row, seen)) return false;
    }
    if (!(seen & 1) || !(seen & (1u << own))) return invalid("missing team");
    if (!fill_features(PyTuple_GET_ITEM(side, 1), row.data() + context_start, globals)
        || !fill_features(PyTuple_GET_ITEM(side, 2), row.data() + mask_start, actions)) return false;
    std::memcpy(dest, row.data(), width * sizeof(float));
    return true;
}

PyObject *pack(PyObject *, PyObject *args) {
    PyObject *batch, *keys;
    if (!PyArg_ParseTuple(args, "OO:pack", &batch, &keys)) return nullptr;
    if (!tuple_size(keys, resist_count)) {
        invalid("invalid resistance columns");
        return nullptr;
    }
    if (!PyTuple_CheckExact(batch) || PyTuple_GET_SIZE(batch) < 1 || PyTuple_GET_SIZE(batch) > 2) {
        invalid("expected one or two views");
        return nullptr;
    }
    constexpr int stride = width * sizeof(float);
    auto result = PyBytes_FromStringAndSize(nullptr, PyTuple_GET_SIZE(batch) * stride);
    if (!result) return nullptr;
    for (int j = 0; j < PyTuple_GET_SIZE(batch); ++j) {
        if (!write_side(PyTuple_GET_ITEM(batch, j), keys, PyBytes_AS_STRING(result) + j * stride)) {
            Py_DECREF(result);
            return nullptr;
        }
    }
    return result;
}

PyObject *layout(PyObject *, PyObject *) {
    return Py_BuildValue("((i)(ii)(ii)(iii)(i)(i))", slots, slots, entity, slots, skills,
                         slots, skills, move, globals, actions);
}

PyMethodDef methods[] = {
    {"pack", pack, METH_VARARGS, "Pack one or two trusted views into independent float32 rows."},
    {"layout", layout, METH_NOARGS, "Return compiled observation shapes."},
    {nullptr, nullptr, 0, nullptr}
};
PyModuleDef module = {PyModuleDef_HEAD_INIT, "_seer_observations", nullptr, -1, methods};
} // namespace

PyMODINIT_FUNC PyInit__seer_observations() {
    return PyModule_Create(&module);
}
