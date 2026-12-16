// Shared CLI parsing + TLS profile tables for the DNP3/TLS master and outstation.
#pragma once
#include <opendnp3/channel/TLSConfig.h>
#include <cstdlib>
#include <iostream>
#include <map>
#include <string>

struct Args
{
    std::map<std::string, std::string> kv;
    Args(int argc, char** argv)
    {
        for (int i = 1; i + 1 < argc; i += 2)
            kv[std::string(argv[i]).substr(2)] = argv[i + 1];  // --key value
    }
    std::string get(const std::string& k, const std::string& d) const
    {
        auto it = kv.find(k);
        return it == kv.end() ? d : it->second;
    }
    int geti(const std::string& k, int d) const { return std::stoi(get(k, std::to_string(d))); }
};

// Key-exchange profiles (same names as modbus/pqc_tls.py). Anything else is passed to OpenSSL as is.
inline std::string GroupFor(const std::string& p)
{
    static const std::map<std::string, std::string> m{{"ecdhe", "X25519"},
                                                      {"p256", "secp256r1"},
                                                      {"hybrid", "X25519MLKEM768"},
                                                      {"mlkem512", "MLKEM512"},
                                                      {"mlkem768", "MLKEM768"},
                                                      {"mlkem1024", "MLKEM1024"}};
    auto it = m.find(p);
    return it == m.end() ? p : it->second;
}

// Offer only the algorithm under test: keeps ClientHello small and makes the
// test fail loudly if the peer's cert does not match.
inline std::string SigalgFor(const std::string& s)
{
    static const std::map<std::string, std::string> m{
        {"ecdsa-p256", "ECDSA+SHA256"}, {"mldsa44", "mldsa44"}, {"mldsa65", "mldsa65"}, {"p256_mldsa44", "p256_mldsa44"}};
    auto it = m.find(s);
    return it == m.end() ? s : it->second;
}

// role: "server" (outstation) or "client" (master). certdir/<sig>/{ca,server,client}.{crt,key}
inline opendnp3::TLSConfig MakeTLS(const Args& a, const std::string& role)
{
    const auto sig = a.get("sig", "mldsa44");
    const auto dir = a.get("certdir", "../certs") + "/" + sig + "/";
    // TLS 1.3 only: the PQC groups are TLS 1.3 only, and it is what IEC 62351-3 Ed.2 points to.
    return opendnp3::TLSConfig(dir + "ca.crt", dir + role + ".crt", dir + role + ".key",
                               false, false, false, true, "", GroupFor(a.get("group", "hybrid")), SigalgFor(sig));
}
