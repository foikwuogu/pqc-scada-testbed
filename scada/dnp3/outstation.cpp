// DNP3/TLS outstation (RTU) on the PQC TLS stack.
//   dnp3-outstation --group X25519MLKEM768 --sig mldsa44 [--port 20001] [--certdir certs] [--updates-ms 1000]
//              [--confirm-timeout-ms N]  solicited/unsolicited confirm timeout (OpenDNP3 default 5000)
// IEC 62351-3 / IEEE 1815 DNP3-over-TLS conventionally uses TCP 19999; we default to 20001 (unprivileged).
#include "common.h"

#include <opendnp3/ConsoleLogger.h>
#include <opendnp3/DNP3Manager.h>
#include <opendnp3/channel/PrintingChannelListener.h>
#include <opendnp3/outstation/DefaultOutstationApplication.h>
#include <opendnp3/outstation/SimpleCommandHandler.h>
#include <opendnp3/outstation/UpdateBuilder.h>

#include <chrono>
#include <thread>

using namespace opendnp3;

int main(int argc, char* argv[])
{
    Args a(argc, argv);
    const auto port = a.geti("port", 20001);
    const auto updMs = a.geti("updates-ms", 1000);
    std::cout << "outstation: group=" << a.get("group", "X25519MLKEM768") << " sig=" << a.get("sig", "mldsa44")
              << " port=" << port << std::endl;

    DNP3Manager manager(1, ConsoleLogger::Create());
    std::shared_ptr<IChannel> channel;
    try
    {
        channel = manager.AddTLSServer("tls-server", levels::NORMAL, ServerAcceptMode::CloseExisting,
                                       IPEndpoint(a.get("bind", "0.0.0.0"), static_cast<uint16_t>(port)), MakeTLS(a, "server"),
                                       PrintingChannelListener::Create());
    }
    catch (const std::exception& e)
    {
        std::cerr << "TLS server setup failed: " << e.what() << std::endl;
        return 1;
    }

    // Small RTU: 10 binaries, 10 analogs, 10 counters, 4 binary outputs (CROB targets)
    OutstationStackConfig cfg(DatabaseConfig(10));
    cfg.outstation.eventBufferConfig = EventBufferConfig::AllTypes(100);
    cfg.outstation.params.allowUnsolicited = true;
    // Application-layer confirm timeouts. The OpenDNP3 default (5 s) is the "default" configuration of the
    // results; narrowband-radio deployments usually raise it ("tuned" configuration, --confirm-timeout-ms 60000).
    if (a.geti("confirm-timeout-ms", 0) > 0)
    {
        cfg.outstation.params.solConfirmTimeout = TimeDuration::Milliseconds(a.geti("confirm-timeout-ms", 0));
        cfg.outstation.params.unsolConfirmTimeout = TimeDuration::Milliseconds(a.geti("confirm-timeout-ms", 0));
    }
    cfg.link.LocalAddr = 10;
    cfg.link.RemoteAddr = 1;
    auto outstation = channel->AddOutstation("outstation", SuccessCommandHandler::Create(),
                                             DefaultOutstationApplication::Create(), cfg);
    outstation->Enable();

    // Change a few points periodically so polls return events
    double v = 0;
    uint32_t c = 0;
    while (true)
    {
        std::this_thread::sleep_for(std::chrono::milliseconds(updMs));
        UpdateBuilder b;
        b.Update(Analog(v += 0.5), 0);
        b.Update(Counter(++c), 0);
        b.Update(Binary(c % 2 == 0), 0);
        outstation->Apply(b.Build());
    }
}
