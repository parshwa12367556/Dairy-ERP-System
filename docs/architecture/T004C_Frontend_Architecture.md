# T004-C Frontend architecture

**Status:** Initial architecture draft

[Architecture overview](T004_System_Architecture.md)

Use React, TypeScript and Vite, with Tailwind CSS and a shared component library. Give each portal its own routes and permission-aware navigation. Staff routes expose only assigned operational screens. Server authorization governs every protected request.

Support English, Marathi and Kannada, INR formatting and Asia/Kolkata display rules. Provide explicit pending sync, rejected and conflict states for offline operations. Keep financial authorization, restoration and quality release online. Confirm accessibility and low-connectivity behavior in representative branch workflows.
