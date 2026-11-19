// Load React's page-rendering tool and our main App component
import {createRoot} from "react-dom/client";
import App from "./App.jsx";

// Find the HTML element with id="root" where the app will appear
const container = document.getElementById("root");

// Create a React root that manages the contents of that HTML element
const root = createRoot(container);
// Ask React to display the App component inside the container
root.render(<App />);
