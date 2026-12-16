// Shared CLI parsing and TLS set-up for the DNP3/TLS master and outstation.
#pragma once
#include <opendnp3/channel/TLSConfig.h>
#include <cstdlib>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>

struct Args
{
    std::map<std::string, std::string> kv;
    Args(int argc, char** argv)
    {
        for (int i = 1; i + 1 < argc; i += 2)
        {
            std::string k(argv[i]);
            if (k.rfind("--", 0) != 0)
                throw std::invalid_argument("expected --key value pairs, got " + k);
            kv[k.substr(2)] = argv[i + 1];
        }
    }
    std::string get(const std::string& k, const std::string& d) const
    {
        auto it = kv.find(k);
        return it == kv.end() ? d : it->second;
    }
    int geti(const std::string& k, int d) const { return std::stoi(get(k, std::to_string(d))); }
};

// Offer only the algorithm under test: keeps ClientHello small and makes the test fail
// loudly if the peer's certificate does not match.
inline std::string SigalgFor(const std::string& s)
{
    static const std::map<std::string, std::string> m{
        {"ecdsa-p256", "ECDSA+SHA256"}, {"rsa2048", "rsa_pss_rsae_sha256"},
        {"mldsa44", "mldsa44"}, {"mldsa65", "mldsa65"}, {"mldsa87", "mldsa87"}};
    auto it = m.find(s);
    return it == m.end() ? s : it->second;
}

// role: "server" (outstation) or "client" (master).
// Certificates come from `bin/pqbench certs` + scada/prep_certs.sh:
//   certs/<sig>/root.pem (trust anchor), <role>-chain.pem (leaf + intermediate), <role>.key
// Sending leaf + intermediate and trusting the root is the same PKI shape as Phases A and B.
inline opendnp3::TLSConfig MakeTLS(const Args& a, const std::string& role)
{
    const auto sig = a.get("sig", "mldsa44");
    const auto dir = a.get("certdir", "certs") + "/" + sig + "/";
    // TLS 1.3 only (ML-KEM groups exist only in TLS 1.3), mutual authentication (IEC 62351-3).
    return opendnp3::TLSConfig(dir + "root.pem", dir + role + "-chain.pem", dir + role + ".key",
                               false, false, false, true, "", a.get("group", "X25519MLKEM768"), SigalgFor(sig));
}
