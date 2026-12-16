// DNP3/TLS master on the PQC TLS stack. One JSON line per connection:
//   handshake_ms  : TCP connect start -> TLS 1.3 handshake done (from OpenDNP3's own
//                   "Connecting to" / "Connected to" log events, so SSL_CTX setup is excluded)
//   open_ms       : channel OPENING -> OPEN (adds SSL_CTX creation: cert + key loading, provider init)
//   integrity_ms  : startup integrity poll (Class 1/2/3/0) round trip after OPEN
//   poll_ms_*     : event (Class 1/2/3) poll round trips
//   crob_ok       : one Direct Operate on binary output 0
//   dnp3-master --host 127.0.0.1 --group X25519MLKEM768 --sig mldsa44 --connects 5 --polls 10 [--timeout-ms 15000]
//               [--label TEXT]   copied into every JSON line (profile|loss|... in Phase C runs)
#include "common.h"

#include <opendnp3/ConsoleLogger.h>
#include <opendnp3/DNP3Manager.h>
#include <opendnp3/master/DefaultMasterApplication.h>
#include <opendnp3/master/ISOEHandler.h>
#include <opendnp3/master/ITaskCallback.h>

#include <algorithm>
#include <chrono>
#include <future>
#include <sstream>
#include <vector>

using namespace opendnp3;
using Clock = std::chrono::steady_clock;

static double ms(Clock::time_point a, Clock::time_point b)
{
    return std::chrono::duration<double, std::milli>(b - a).count();
}

// Records when the channel goes OPENING / OPEN
struct Listener : IChannelListener
{
    std::mutex m;
    Clock::time_point opening{}, open{};
    std::promise<void> opened;
    bool fired = false;
    void OnStateChange(ChannelState s) override
    {
        std::lock_guard<std::mutex> l(m);
        if (s == ChannelState::OPENING && opening == Clock::time_point{})
            opening = Clock::now();
        if (s == ChannelState::OPEN && !fired)
        {
            open = Clock::now();
            fired = true;
            opened.set_value();
        }
    }
};

// Timestamps OpenDNP3's TLS client log events; forwards WARN+ to the console.
struct TimingLog : ILogHandler
{
    std::mutex m;
    Clock::time_point connecting{}, connected{};
    std::shared_ptr<ILogHandler> console = ConsoleLogger::Create();
    void log(ModuleId mod, const char* id, LogLevel lvl, char const* loc, char const* msg) override
    {
        const auto now = Clock::now();
        std::string s(msg);
        {
            std::lock_guard<std::mutex> l(m);
            if (s.rfind("Connecting to:", 0) == 0)
                connecting = now;
            else if (s.rfind("Connected to:", 0) == 0)
                connected = now;
        }
        if (lvl.value & (flags::WARN.value | flags::ERR.value | flags::EVENT.value))
            console->log(mod, id, lvl, loc, msg);
    }
    void reset()
    {
        std::lock_guard<std::mutex> l(m);
        connecting = connected = Clock::time_point{};
    }
};

// Fulfils a promise when a master task finishes
struct TaskDone : ITaskCallback
{
    std::promise<TaskCompletion> p;
    bool set = false;
    void OnStart() override {}
    void OnComplete(TaskCompletion r) override
    {
        if (!set)
        {
            set = true;
            p.set_value(r);
        }
    }
    void OnDestroyed() override {}
};

struct NullSOE : ISOEHandler
{
    void BeginFragment(const ResponseInfo&) override {}
    void EndFragment(const ResponseInfo&) override {}
#define IGN(T) \
    void Process(const HeaderInfo&, const ICollection<Indexed<T>>&) override {}
    IGN(Binary) IGN(DoubleBitBinary) IGN(Analog) IGN(Counter) IGN(FrozenCounter) IGN(BinaryOutputStatus)
    IGN(AnalogOutputStatus) IGN(OctetString) IGN(TimeAndInterval) IGN(BinaryCommandEvent) IGN(AnalogCommandEvent)
#undef IGN
    void Process(const HeaderInfo&, const ICollection<DNPTime>&) override {}
};

int main(int argc, char* argv[])
{
    Args a(argc, argv);
    const auto host = a.get("host", "127.0.0.1");
    const auto port = a.geti("port", 20001);
    const int connects = a.geti("connects", 5), polls = a.geti("polls", 10);
    const auto timeout = std::chrono::milliseconds(a.geti("timeout-ms", 15000));
    const auto group = a.get("group", "X25519MLKEM768"), sig = a.get("sig", "mldsa44"), label = a.get("label", "");

    auto tlog = std::make_shared<TimingLog>();
    DNP3Manager manager(1, tlog);
    auto soe = std::make_shared<NullSOE>();
    std::vector<double> hsAll;
    int failed = 0;

    for (int i = 0; i < connects; ++i)
    {
        std::ostringstream out;
        out << "{\"label\": \"" << label << "\", \"proto\": \"dnp3\", \"group\": \"" << group << "\", \"sig\": \"" << sig << "\", \"i\": " << i;
        tlog->reset();
        auto listener = std::make_shared<Listener>();
        auto opened = listener->opened.get_future();
        std::shared_ptr<IChannel> ch;
        try
        {
            // no automatic reconnect inside one measurement: one attempt, then report
            ch = manager.AddTLSClient("tls-client-" + std::to_string(i), levels::NORMAL,
                                      ChannelRetry(TimeDuration::Seconds(60), TimeDuration::Seconds(60)),
                                      {IPEndpoint(host, static_cast<uint16_t>(port))}, "0.0.0.0", MakeTLS(a, "client"), listener);
        }
        catch (const std::exception& e)
        {
            std::cout << out.str() << ", \"ok\": false, \"error\": \"setup: " << e.what() << "\"}" << std::endl;
            return 1;
        }

        MasterStackConfig cfg;
        cfg.master.responseTimeout = TimeDuration::Milliseconds(timeout.count());
        // OpenDNP3 drops a queued task that cannot start within 10 s (default). On 19.2 kbps links the
        // master start-up sequence after a large ML-DSA handshake can take longer, so the integrity poll
        // would fail with FAILURE_START_TIMEOUT although the session is fine. Give it the full timeout.
        cfg.master.taskStartTimeout = TimeDuration::Milliseconds(timeout.count());
        cfg.master.disableUnsolOnStartup = true;
        cfg.master.startupIntegrityClassMask = ClassField::AllClasses();
        cfg.link.LocalAddr = 1;
        cfg.link.RemoteAddr = 10;
        auto integrity = std::make_shared<TaskDone>();
        auto integrityF = integrity->p.get_future();
        // integrity poll is queued as a normal task so we can time it
        cfg.master.startupIntegrityClassMask = ClassField::None();
        auto master = ch->AddMaster("master", soe, DefaultMasterApplication::Create(), cfg);
        const auto t0 = Clock::now();
        master->Enable();

        bool ok = opened.wait_for(timeout) == std::future_status::ready;
        if (!ok)
        {
            out << ", \"ok\": false, \"error\": \"no TLS session within timeout\"";
        }
        else
        {
            const double openMs = ms(listener->opening == Clock::time_point{} ? t0 : listener->opening, listener->open);
            double hs;
            {
                std::lock_guard<std::mutex> l(tlog->m);
                hs = (tlog->connecting != Clock::time_point{} && tlog->connected != Clock::time_point{})
                    ? ms(tlog->connecting, tlog->connected)
                    : openMs;
            }
            out << ", \"handshake_ms\": " << hs << ", \"open_ms\": " << openMs;
            const auto ti = Clock::now();
            master->ScanClasses(ClassField::AllClasses(), soe, TaskConfig::With(integrity));
            const bool ready = integrityF.wait_for(timeout) == std::future_status::ready;
            const TaskCompletion ic = ready ? integrityF.get() : TaskCompletion::FAILURE_RESPONSE_TIMEOUT;
            if (ic != TaskCompletion::SUCCESS)
            {
                ok = false;
                out << ", \"ok\": false, \"error\": \"integrity poll failed\", \"task_result\": \""
                    << (ready ? TaskCompletionSpec::to_string(ic) : "NO_CALLBACK_WITHIN_TIMEOUT") << "\"";
            }
            else
            {
                out << ", \"integrity_ms\": " << ms(ti, Clock::now());
                std::vector<double> rtt;
                for (int p = 0; p < polls && ok; ++p)
                {
                    auto cb = std::make_shared<TaskDone>();
                    auto f = cb->p.get_future();
                    const auto tp = Clock::now();
                    master->ScanClasses(ClassField::AllEventClasses(), soe, TaskConfig::With(cb));
                    ok = f.wait_for(timeout) == std::future_status::ready && f.get() == TaskCompletion::SUCCESS;
                    if (ok)
                        rtt.push_back(ms(tp, Clock::now()));
                }
                std::promise<bool> crob;
                auto crobF = crob.get_future();
                master->DirectOperate(ControlRelayOutputBlock(OperationType::LATCH_ON), 0,
                                      [&crob](const ICommandTaskResult& r) {
                                          bool good = r.summary == TaskCompletion::SUCCESS;
                                          r.ForeachItem([&good](const CommandPointResult& p) {
                                              good = good && p.status == CommandStatus::SUCCESS;
                                          });
                                          crob.set_value(good);
                                      });
                const bool crobOk = crobF.wait_for(timeout) == std::future_status::ready && crobF.get();
                std::sort(rtt.begin(), rtt.end());
                if (!rtt.empty())
                    out << ", \"poll_ms_median\": " << rtt[rtt.size() / 2] << ", \"poll_ms_max\": " << rtt.back();
                out << ", \"crob_ok\": " << (crobOk ? "true" : "false");
                ok = ok && crobOk;
                out << ", \"ok\": " << (ok ? "true" : "false");
                if (ok)
                    hsAll.push_back(hs);
            }
        }
        if (!ok)
            ++failed;
        std::cout << out.str() << "}" << std::endl;
        ch->Shutdown();
    }
    std::sort(hsAll.begin(), hsAll.end());
    std::cout << "{\"summary\": true, \"proto\": \"dnp3\", \"group\": \"" << group << "\", \"sig\": \"" << sig
              << "\", \"ok\": " << hsAll.size() << ", \"failed\": " << failed << ", \"handshake_ms_median\": "
              << (hsAll.empty() ? std::string("null") : std::to_string(hsAll[hsAll.size() / 2])) << "}" << std::endl;
    return failed ? 2 : 0;
}
