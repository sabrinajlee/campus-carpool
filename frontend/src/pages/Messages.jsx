import { Card, PageHeader } from "../components";
import "./Messages.css";

// Messages: in-app chat is a later feature, so this tab only says it's coming soon.
// Until then, riders and drivers contact each other with the phone and email that
// Ride details shows once a request is accepted.

export default function Messages() {
  return (
    <main className="page">
      <PageHeader title="Messages" />
      <Card className="messages-soon">
        <span className="messages-soon-badge">Coming soon</span>
        <p className="messages-soon-text">
          Chatting with your driver or riders in the app is coming in a later update. For now, once a request is
          accepted, you can reach each other using the phone number and email shown on the ride details.
        </p>
      </Card>
    </main>
  );
}
